"""CalorieCalculator: all calorie maths in one place (FR-6, FR-8, FR-9, FR-10, NFR-11).

Pure functions: plain numbers in, plain numbers out. No database, HTTP or UI imports.
"""
import math
from dataclasses import dataclass

MAX_LOSS_LB_PER_WEEK = 2.0   # FR-9
MIN_DAILY_KCAL = 1200        # FR-10
KCAL_PER_LB = 3500           # FR-8


@dataclass(frozen=True)
class GoalResult:
    daily_kcal: int
    cap_applied: bool = False
    earliest_safe_days: int | None = None
    floor_applied: bool = False


def bmr(weight_kg: float, height_cm: float, age: int, sex: str) -> float:
    """Mifflin-St Jeor resting energy (kcal/day)."""
    base = 10 * weight_kg + 6.25 * height_cm - 5 * age
    return base + 5 if sex == "male" else base - 161


def activity_factor(workouts_per_week: int) -> float:
    """FR-6 activity factor table."""
    if not 0 <= workouts_per_week <= 7:
        raise ValueError("workouts per week must be 0-7")
    if workouts_per_week == 0:
        return 1.2
    if workouts_per_week <= 2:
        return 1.375
    if workouts_per_week <= 5:
        return 1.55
    return 1.725


def maintenance(bmr_kcal: float, workouts_per_week: int) -> int:
    """FR-6: BMR x activity factor, rounded to the nearest 10 kcal."""
    return int(round(bmr_kcal * activity_factor(workouts_per_week), -1))


def daily_goal(maintenance_kcal: int, lb_change: float, days: int) -> GoalResult:
    """FR-8 goal, FR-9 cap, FR-10 floor. lb_change < 0 means weight loss."""
    if lb_change >= 0:  # B1: gain or maintain
        return GoalResult(round(maintenance_kcal + lb_change * KCAL_PER_LB / days))
    lb_to_lose = -lb_change
    rate = lb_to_lose / (days / 7)
    cap_applied, safe_days = False, None
    if rate > MAX_LOSS_LB_PER_WEEK:  # B2: too fast, cap it
        cap_applied = True
        safe_days = math.ceil(lb_to_lose / MAX_LOSS_LB_PER_WEEK * 7)
        rate = MAX_LOSS_LB_PER_WEEK
    goal = round(maintenance_kcal - rate * KCAL_PER_LB / 7)
    if goal < MIN_DAILY_KCAL:  # B3: below the floor
        return GoalResult(MIN_DAILY_KCAL, cap_applied, safe_days, floor_applied=True)
    return GoalResult(goal, cap_applied, safe_days)  # B4: loss within limits


def macro_kcal(protein_g: float, carbs_g: float, fat_g: float) -> float:
    """FR-13: 4 kcal per gram of protein or carbs, 9 per gram of fat."""
    return 4 * protein_g + 4 * carbs_g + 9 * fat_g


def exercise_kcal(met: float, weight_kg: float, minutes: float) -> int:
    """FR-17: MET x body weight (kg) x hours, rounded to the nearest whole kcal."""
    return round(met * weight_kg * minutes / 60)


def remaining(goal_kcal: int, eaten_kcal: float) -> int:
    """FR-18: remaining = goal - eaten. Burned calories are shown but not added back."""
    return round(goal_kcal - eaten_kcal)
