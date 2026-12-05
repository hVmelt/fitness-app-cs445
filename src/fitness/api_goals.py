"""Goal Service API: profile (FR-4, FR-5) and weight goal (FR-6 to FR-10, UC-5)."""
from datetime import timedelta

from flask import Blueprint, g, jsonify, request

from fitness.auth import login_required
from fitness.common import AGE, HEIGHT_CM, LB_PER_KG, WEIGHT_KG, ApiError, number, parse_day, today
from fitness.db import get_db
from fitness.goal_service import GoalRequest, GoalService, Profile

bp = Blueprint("goals", __name__, url_prefix="/api")

EPS = 0.05  # tolerance for unit conversion at the range edges
DISCLAIMER = "This app gives estimates, not medical advice. Talk to a doctor before starting a diet."


def nice_date(iso_day: str) -> str:
    d = parse_day(iso_day)
    return f"{d:%b} {d.day}, {d.year}"


def profile_json(row):
    return {"height_cm": row["height_cm"], "weight_kg": row["weight_kg"], "age": row["age"], "sex": row["sex"]}


def load_profile():
    return get_db().execute("SELECT * FROM profiles WHERE user_id = ?", (g.user_id,)).fetchone()


@bp.get("/profile")
@login_required
def get_profile():
    row = load_profile()
    if row is None:
        raise ApiError(404, "No profile yet")
    return jsonify(profile_json(row))


@bp.put("/profile")
@login_required
def put_profile():
    body = request.get_json(silent=True) or {}
    errors = []
    height = number(body, "height_cm", HEIGHT_CM[0] - EPS, HEIGHT_CM[1] + EPS, "48–96 in (122–244 cm)", errors)
    weight = number(body, "weight_kg", WEIGHT_KG[0] - EPS, WEIGHT_KG[1] + EPS, "50–700 lb (23–318 kg)", errors)
    age = number(body, "age", *AGE, "18–100", errors, integer=True)
    sex = body.get("sex")
    if sex not in ("female", "male"):
        errors.append({"field": "sex", "message": "Choose female or male"})
    if errors:
        raise ApiError(422, "Please fix the highlighted fields", errors)
    db = get_db()
    db.execute("""INSERT INTO profiles (user_id, height_cm, weight_kg, age, sex) VALUES (?,?,?,?,?)
                  ON CONFLICT(user_id) DO UPDATE SET height_cm=excluded.height_cm, weight_kg=excluded.weight_kg,
                  age=excluded.age, sex=excluded.sex""", (g.user_id, height, weight, age, sex))
    db.commit()
    return jsonify(profile_json(load_profile()))


def goal_json(row, current_weight_kg=None):
    days = (parse_day(row["target_date"]) - parse_day(row["created_day"])).days
    lb_change = (row["target_weight_kg"] - (current_weight_kg or row["target_weight_kg"])) * LB_PER_KG
    notices = []
    if row["cap_applied"]:
        notices.append(f"That pace is faster than 2 lb a week, so your goal uses 2 lb a week. "
                       f"The earliest safe date for your target is {nice_date(row['earliest_safe_date'])}.")
    if row["floor_applied"]:
        notices.append("Your goal was raised to 1,200 kcal a day, the minimum this app will set.")
    return {
        "id": row["id"], "target_weight_kg": row["target_weight_kg"], "target_date": row["target_date"],
        "workouts_per_week": row["workouts_per_week"], "maintenance_kcal": row["maintenance_kcal"],
        "daily_goal_kcal": row["daily_goal_kcal"], "cap_applied": bool(row["cap_applied"]),
        "earliest_safe_date": row["earliest_safe_date"], "floor_applied": bool(row["floor_applied"]),
        "weekly_change_lb": round(max(-2.0, lb_change / (days / 7)), 2) if days else 0.0,
        "set_on": row["created_day"], "notices": notices, "disclaimer": DISCLAIMER,
    }


@bp.post("/goals")
@login_required
def set_goal():
    prof = load_profile()
    if prof is None:
        raise ApiError(409, "Complete your profile first")
    body = request.get_json(silent=True) or {}
    errors = []
    target_kg = number(body, "target_weight_kg", 0, 10_000, "50–700 lb (23–318 kg)", errors)
    workouts = number(body, "workouts_per_week", -100, 100, "0–7", errors, integer=True)
    target_date = parse_day(body.get("target_date"), "target_date") if body.get("target_date") else None
    if target_date is None:
        errors.append({"field": "target_date", "message": "Required"})
    if errors:
        raise ApiError(422, "Please fix the highlighted fields", errors)
    service = GoalService(today())
    req = GoalRequest(round(target_kg * LB_PER_KG, 1), target_date, workouts)
    field_errors = service.validate(req)
    if field_errors:
        names = {"target_weight": "target_weight_kg"}
        raise ApiError(422, "Please fix the highlighted fields",
                       [{"field": names.get(e.field, e.field), "message": f"Allowed range: {e.allowed_range}"}
                        for e in field_errors])
    maint, result = service.calculate(Profile(prof["weight_kg"], prof["height_cm"], prof["age"], prof["sex"]), req)
    safe = (today() + timedelta(days=result.earliest_safe_days)).isoformat() if result.earliest_safe_days else None
    db = get_db()
    db.execute("UPDATE goals SET active = 0 WHERE user_id = ?", (g.user_id,))
    cur = db.execute("""INSERT INTO goals (user_id, target_weight_kg, target_date, workouts_per_week, maintenance_kcal,
                        daily_goal_kcal, cap_applied, earliest_safe_date, floor_applied, created_day)
                        VALUES (?,?,?,?,?,?,?,?,?,?)""",
                     (g.user_id, target_kg, target_date.isoformat(), workouts, maint, result.daily_kcal,
                      int(result.cap_applied), safe, int(result.floor_applied), today().isoformat()))
    db.commit()
    row = db.execute("SELECT * FROM goals WHERE id = ?", (cur.lastrowid,)).fetchone()
    return jsonify(goal_json(row, prof["weight_kg"])), 201


@bp.get("/goals/current")
@login_required
def current_goal():
    row = get_db().execute("SELECT * FROM goals WHERE user_id = ? AND active = 1", (g.user_id,)).fetchone()
    if row is None:
        raise ApiError(404, "No goal yet")
    prof = load_profile()
    return jsonify(goal_json(row, prof["weight_kg"] if prof else None))
