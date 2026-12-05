"""Diary Service API: food/exercise search, custom foods, and log entries (FR-11 to FR-14, FR-17)."""
from flask import Blueprint, g, jsonify, request

from fitness import calorie_calculator as calc
from fitness.auth import login_required, owned_row
from fitness.common import ApiError, in_edit_window, number, parse_day, today
from fitness.db import get_db

bp = Blueprint("diary", __name__, url_prefix="/api")

MAX_FOOD_KCAL = 10_000      # custom food limit per serving
SEARCH_LIMIT = 20           # FR-11
AMOUNT_RULES = {            # kind -> (min, max, step, label)
    "food": (0.25, 20, 0.25, "0.25–20 servings in steps of 0.25"),
    "recipe": (0.25, 20, 0.25, "0.25–20 portions in steps of 0.25"),
    "exercise": (1, 600, 1, "1–600 minutes"),
}


def food_json(row):
    return {"id": row["id"], "name": row["name"], "serving": row["serving"], "kcal": row["kcal"],
            "protein": row["protein"], "carbs": row["carbs"], "fat": row["fat"], "custom": row["owner_id"] is not None}


def entry_json(row):
    a = row["amount"]
    return {"id": row["id"], "date": row["day"], "kind": row["kind"], "label": row["label"],
            "amount": a, "unit": row["unit"], "kcal": round(row["unit_kcal"] * a),
            "protein": round(row["unit_protein"] * a, 1), "carbs": round(row["unit_carbs"] * a, 1),
            "fat": round(row["unit_fat"] * a, 1), "editable": in_edit_window(parse_day(row["day"]))}


def visible_food(food_id):
    row = get_db().execute("SELECT * FROM foods WHERE id = ? AND (owner_id IS NULL OR owner_id = ?)",
                           (food_id, g.user_id)).fetchone()
    if row is None:
        raise ApiError(404, "Food not found")
    return row


def check_amount(kind, body, field, errors):
    lo, hi, step, label = AMOUNT_RULES[kind]
    val = number(body, field, lo, hi, label, errors)
    if val is not None and abs(val / step - round(val / step)) > 1e-9:
        errors.append({"field": field, "message": f"Allowed: {label}"})
        return None
    return val


def entry_day(body):
    day = parse_day(body["date"]) if body.get("date") else today()
    if not in_edit_window(day):
        raise ApiError(422, "You can only log today or the previous 7 days",
                       [{"field": "date", "message": "Today or the previous 7 days"}])
    return day


def add_entry(day, kind, label, amount, unit, unit_kcal, protein=0.0, carbs=0.0, fat=0.0):
    """The one place entries are written. Recipe Service calls this too."""
    db = get_db()
    cur = db.execute("""INSERT INTO entries (user_id, day, kind, label, amount, unit, unit_kcal, unit_protein,
                        unit_carbs, unit_fat) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                     (g.user_id, day.isoformat(), kind, label, amount, unit, unit_kcal, protein, carbs, fat))
    db.commit()   # committed before the API reports success (NFR-7)
    return db.execute("SELECT * FROM entries WHERE id = ?", (cur.lastrowid,)).fetchone()


@bp.get("/foods")
@login_required
def search_foods():
    q = (request.args.get("q") or "").strip()
    if len(q) < 2:
        return jsonify([])
    rows = get_db().execute(
        """SELECT * FROM foods WHERE name LIKE ? AND (owner_id IS NULL OR owner_id = ?)
           ORDER BY name LIKE ? DESC, owner_id IS NULL, name LIMIT ?""",
        (f"%{q}%", g.user_id, f"{q}%", SEARCH_LIMIT)).fetchall()
    return jsonify([food_json(r) for r in rows])


@bp.post("/foods")
@login_required
def create_food():
    body = request.get_json(silent=True) or {}
    errors = []
    name, serving = (body.get("name") or "").strip(), (body.get("serving") or "").strip()
    if not 1 <= len(name) <= 80:
        errors.append({"field": "name", "message": "Enter a name (up to 80 characters)"})
    if not 1 <= len(serving) <= 60:
        errors.append({"field": "serving", "message": "Describe one serving, e.g. 1 cup"})
    kcal = number(body, "kcal", 0, MAX_FOOD_KCAL, f"0–{MAX_FOOD_KCAL:,} kcal per serving", errors)
    macros = [number(body, m, 0, 1000, "0–1,000 g", errors, required=False) or 0 for m in ("protein", "carbs", "fat")]
    if errors:
        raise ApiError(422, "Please fix the highlighted fields", errors)
    db = get_db()
    cur = db.execute("INSERT INTO foods (name, serving, kcal, protein, carbs, fat, owner_id) VALUES (?,?,?,?,?,?,?)",
                     (name, serving, kcal, *macros, g.user_id))
    db.commit()
    return jsonify(food_json(db.execute("SELECT * FROM foods WHERE id = ?", (cur.lastrowid,)).fetchone())), 201


@bp.get("/exercises")
@login_required
def search_exercises():
    q = (request.args.get("q") or "").strip()
    sql, args = "SELECT * FROM exercises ORDER BY name LIMIT ?", (50,)
    if len(q) >= 2:
        sql, args = "SELECT * FROM exercises WHERE name LIKE ? ORDER BY name LIMIT ?", (f"%{q}%", SEARCH_LIMIT)
    return jsonify([{"id": r["id"], "name": r["name"], "met": r["met"]} for r in get_db().execute(sql, args)])


@bp.get("/entries")
@login_required
def list_entries():
    day = parse_day(request.args.get("date") or today().isoformat())
    rows = get_db().execute("SELECT * FROM entries WHERE user_id = ? AND day = ? ORDER BY id",
                            (g.user_id, day.isoformat())).fetchall()
    return jsonify([entry_json(r) for r in rows])


@bp.post("/entries")
@login_required
def create_entry():
    body = request.get_json(silent=True) or {}
    kind = body.get("kind")
    errors = []
    if kind == "food":
        food = visible_food(body.get("food_id"))
        servings = check_amount("food", body, "servings", errors)
        if errors:
            raise ApiError(422, "Please fix the highlighted fields", errors)
        row = add_entry(entry_day(body), "food", food["name"], servings, "serving",
                        food["kcal"], food["protein"], food["carbs"], food["fat"])
    elif kind == "quick":
        p, c, f = (number(body, m, 0, 500, "0–500 g", errors) for m in ("protein", "carbs", "fat"))
        label = (body.get("label") or "").strip()[:80] or "Quick macros"
        if errors:
            raise ApiError(422, "Please fix the highlighted fields", errors)
        row = add_entry(entry_day(body), "quick", label, 1, "entry", calc.macro_kcal(p, c, f), p, c, f)
    elif kind == "exercise":
        ex = get_db().execute("SELECT * FROM exercises WHERE id = ?", (body.get("exercise_id"),)).fetchone()
        if ex is None:
            raise ApiError(404, "Exercise not found")
        prof = get_db().execute("SELECT weight_kg FROM profiles WHERE user_id = ?", (g.user_id,)).fetchone()
        if prof is None:
            raise ApiError(409, "Complete your profile first, so we know your weight")
        minutes = check_amount("exercise", body, "minutes", errors)
        if errors:
            raise ApiError(422, "Please fix the highlighted fields", errors)
        per_minute = ex["met"] * prof["weight_kg"] / 60
        row = add_entry(entry_day(body), "exercise", ex["name"], minutes, "min", per_minute)
    else:
        raise ApiError(422, "kind must be food, quick or exercise (recipes are logged from /api/recipes)")
    return jsonify(entry_json(row)), 201


@bp.put("/entries/<int:entry_id>")
@login_required
def update_entry(entry_id):
    row = owned_row("entries", entry_id)
    if not in_edit_window(parse_day(row["day"])):
        raise ApiError(422, "Only entries from today or the previous 7 days can be changed")
    body = request.get_json(silent=True) or {}
    errors = []
    db = get_db()
    if row["kind"] == "quick":
        p, c, f = (number(body, m, 0, 500, "0–500 g", errors) for m in ("protein", "carbs", "fat"))
        if errors:
            raise ApiError(422, "Please fix the highlighted fields", errors)
        db.execute("UPDATE entries SET unit_kcal=?, unit_protein=?, unit_carbs=?, unit_fat=? WHERE id=?",
                   (calc.macro_kcal(p, c, f), p, c, f, entry_id))
    else:
        amount = check_amount(row["kind"], body, "amount", errors)
        if errors:
            raise ApiError(422, "Please fix the highlighted fields", errors)
        db.execute("UPDATE entries SET amount = ? WHERE id = ?", (amount, entry_id))
    db.commit()
    return jsonify(entry_json(db.execute("SELECT * FROM entries WHERE id = ?", (entry_id,)).fetchone()))


@bp.delete("/entries/<int:entry_id>")
@login_required
def delete_entry(entry_id):
    row = owned_row("entries", entry_id)
    if not in_edit_window(parse_day(row["day"])):
        raise ApiError(422, "Only entries from today or the previous 7 days can be deleted")
    db = get_db()
    db.execute("DELETE FROM entries WHERE id = ?", (entry_id,))
    db.commit()
    return "", 204
