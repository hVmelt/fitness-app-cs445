"""Auth Service: accounts, sessions, lockout and password reset (FR-1, FR-2, FR-3, NFR-3, NFR-4)."""
import hashlib
import re
import secrets
import sys
from datetime import datetime, timedelta, timezone
from functools import wraps

import bcrypt
from flask import Blueprint, current_app, g, jsonify, request, session

from fitness.common import ApiError
from fitness.db import get_db

bp = Blueprint("auth", __name__, url_prefix="/api")

MIN_PASSWORD = 8
MAX_FAILED_LOGINS = 10
LOCK_MINUTES = 15
RESET_TOKEN_HOURS = 1
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
GENERIC_LOGIN_ERROR = "Email or password is incorrect"
LOCKED_ERROR = f"Too many failed attempts. Try again in {LOCK_MINUTES} minutes"


class EmailService:
    """Sends reset links. No mail server is configured yet, so it logs the message and keeps an outbox."""

    def __init__(self):
        self.outbox = []

    def send_reset_link(self, email: str, link: str):
        self.outbox.append({"to": email, "link": link})
        print(f"[email] Password reset link for {email}: {link}", file=sys.stderr, flush=True)


def now() -> datetime:
    return current_app.config.get("NOW") or datetime.now(timezone.utc)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def check_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode(), hashed.encode())


def login_required(view):
    """One shared check for every protected route (NFR-4)."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        uid = session.get("user_id")
        if uid is None or get_db().execute("SELECT 1 FROM users WHERE id = ?", (uid,)).fetchone() is None:
            session.clear()
            raise ApiError(401, "Please log in")
        g.user_id = uid
        return view(*args, **kwargs)
    return wrapper


def owned_row(table: str, row_id: int):
    """Fetch a row by id and make sure it belongs to the current user: 404 if missing, 403 if not theirs."""
    row = get_db().execute(f"SELECT * FROM {table} WHERE id = ?", (row_id,)).fetchone()
    if row is None:
        raise ApiError(404, "Not found")
    if row["user_id"] != g.user_id:
        raise ApiError(403, "You do not have access to this item")
    return row


def user_json(row):
    return {"email": row["email"], "units": row["units"], "theme": row["theme"]}


def _credentials():
    body = request.get_json(silent=True) or {}
    return (body.get("email") or "").strip(), body.get("password") or ""


@bp.post("/users")
def register():
    email, password = _credentials()
    errors = []
    if not EMAIL_RE.match(email):
        errors.append({"field": "email", "message": "Enter a valid email address"})
    if len(password) < MIN_PASSWORD:
        errors.append({"field": "password", "message": f"Password must be at least {MIN_PASSWORD} characters"})
    if errors:
        raise ApiError(422, "Please fix the highlighted fields", errors)
    db = get_db()
    if db.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
        raise ApiError(409, "An account with this email already exists")
    cur = db.execute("INSERT INTO users (email, password_hash) VALUES (?, ?)", (email, hash_password(password)))
    db.commit()
    session.clear()
    session["user_id"] = cur.lastrowid
    row = db.execute("SELECT * FROM users WHERE id = ?", (cur.lastrowid,)).fetchone()
    return jsonify(user_json(row)), 201


@bp.post("/sessions")
def login():
    email, password = _credentials()
    db = get_db()
    user = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    if user is None:
        raise ApiError(401, GENERIC_LOGIN_ERROR)
    if user["locked_until"] and datetime.fromisoformat(user["locked_until"]) > now():
        raise ApiError(423, LOCKED_ERROR)
    if check_password(password, user["password_hash"]):
        db.execute("UPDATE users SET failed_logins = 0, locked_until = NULL WHERE id = ?", (user["id"],))
        db.commit()
        session.clear()
        session["user_id"] = user["id"]
        return jsonify(user_json(user))
    failed = user["failed_logins"] + 1
    if failed >= MAX_FAILED_LOGINS:
        until = (now() + timedelta(minutes=LOCK_MINUTES)).isoformat()
        db.execute("UPDATE users SET failed_logins = 0, locked_until = ? WHERE id = ?", (until, user["id"]))
        db.commit()
        raise ApiError(423, LOCKED_ERROR)
    db.execute("UPDATE users SET failed_logins = ? WHERE id = ?", (failed, user["id"]))
    db.commit()
    raise ApiError(401, GENERIC_LOGIN_ERROR)


@bp.delete("/sessions")
def logout():
    session.clear()
    return "", 204


@bp.get("/me")
@login_required
def me():
    row = get_db().execute("SELECT * FROM users WHERE id = ?", (g.user_id,)).fetchone()
    return jsonify(user_json(row))


@bp.put("/settings")
@login_required
def settings():
    body = request.get_json(silent=True) or {}
    db = get_db()
    if "units" in body:
        if body["units"] not in ("us", "metric"):
            raise ApiError(422, "Units must be 'us' or 'metric'")
        db.execute("UPDATE users SET units = ? WHERE id = ?", (body["units"], g.user_id))
    if "theme" in body:
        if body["theme"] not in ("light", "dark"):
            raise ApiError(422, "Theme must be 'light' or 'dark'")
        db.execute("UPDATE users SET theme = ? WHERE id = ?", (body["theme"], g.user_id))
    db.commit()
    return me()


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@bp.post("/password-reset")
def request_reset():
    email, _ = _credentials()
    db = get_db()
    user = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    if user is not None:
        token = secrets.token_urlsafe(32)
        expires = (now() + timedelta(hours=RESET_TOKEN_HOURS)).isoformat()
        db.execute("UPDATE users SET reset_token_hash = ?, reset_expires = ? WHERE id = ?",
                   (_token_hash(token), expires, user["id"]))
        db.commit()
        link = f"{request.host_url}#/reset?token={token}"
        current_app.extensions["email"].send_reset_link(user["email"], link)
    # Same answer either way, so the page never reveals which emails have accounts.
    return jsonify({"message": "If an account exists, we sent a reset link"})


@bp.post("/password-reset/confirm")
def confirm_reset():
    body = request.get_json(silent=True) or {}
    token, password = body.get("token") or "", body.get("password") or ""
    db = get_db()
    user = db.execute("SELECT * FROM users WHERE reset_token_hash = ?", (_token_hash(token),)).fetchone()
    if user is None or datetime.fromisoformat(user["reset_expires"]) < now():
        raise ApiError(400, "This link has expired. Request a new one")
    if len(password) < MIN_PASSWORD:
        raise ApiError(422, "Please fix the highlighted fields",
                       [{"field": "password", "message": f"Password must be at least {MIN_PASSWORD} characters"}])
    db.execute("""UPDATE users SET password_hash = ?, reset_token_hash = NULL, reset_expires = NULL,
                  failed_logins = 0, locked_until = NULL WHERE id = ?""", (hash_password(password), user["id"]))
    db.commit()
    return jsonify({"message": "Password updated. Please log in"})
