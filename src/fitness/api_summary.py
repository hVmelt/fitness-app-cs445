"""Summary Service API: one day's goal, eaten, burned and remaining (FR-18, FR-19)."""
from datetime import timedelta

from flask import Blueprint, g, jsonify, request

from fitness import calorie_calculator as calc
from fitness.api_diary import entry_json
from fitness.auth import login_required
from fitness.common import HISTORY_DAYS, ApiError, parse_day, today
from fitness.db import get_db

bp = Blueprint("summary", __name__, url_prefix="/api")


@bp.get("/summary")
@login_required
def summary():
    day = parse_day(request.args.get("date") or today().isoformat())
    if not today() - timedelta(days=HISTORY_DAYS) <= day <= today():
        raise ApiError(422, f"History covers today and the past {HISTORY_DAYS} days",
                       [{"field": "date", "message": f"Pick a date in the past {HISTORY_DAYS} days"}])
    db = get_db()
    goal = db.execute("""SELECT daily_goal_kcal FROM goals WHERE user_id = ? AND created_day <= ?
                         ORDER BY id DESC LIMIT 1""", (g.user_id, day.isoformat())).fetchone()
    entries = [entry_json(r) for r in db.execute(
        "SELECT * FROM entries WHERE user_id = ? AND day = ? ORDER BY id", (g.user_id, day.isoformat()))]
    food = [e for e in entries if e["kind"] != "exercise"]
    eaten = sum(e["kcal"] for e in food)
    burned = sum(e["kcal"] for e in entries if e["kind"] == "exercise")
    goal_kcal = goal["daily_goal_kcal"] if goal else None
    left = calc.remaining(goal_kcal, eaten) if goal else None
    return jsonify({
        "date": day.isoformat(), "goal_kcal": goal_kcal, "eaten_kcal": eaten, "burned_kcal": burned,
        "remaining_kcal": left, "over_by_kcal": -left if left is not None and left < 0 else 0,
        "macros": {m: round(sum(e[m] for e in food), 1) for m in ("protein", "carbs", "fat")},
        "entries": entries,
    })
