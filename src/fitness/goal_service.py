"""GoalService: coordinates UC-5 Set weight goal (FR-7 validation, then the calculator)."""
from dataclasses import dataclass
from datetime import date

from fitness import calorie_calculator as calc

LB_PER_KG = 2.20462


@dataclass
class Profile:
    weight_kg: float
    height_cm: float
    age: int
    sex: str


@dataclass
class GoalRequest:
    target_weight_lb: float
    target_date: date
    workouts_per_week: int


@dataclass
class FieldError:
    field: str
    allowed_range: str


class ValidationError(Exception):
    def __init__(self, errors: list[FieldError]):
        super().__init__(", ".join(f"{e.field}: {e.allowed_range}" for e in errors))
        self.errors = errors


class GoalService:
    def __init__(self, today: date):
        self.today = today
        self.saved = {}  # in-memory stand-in for GoalRepository

    def validate(self, req: GoalRequest) -> list[FieldError]:
        errors = []
        if not 50 <= req.target_weight_lb <= 700:
            errors.append(FieldError("target_weight", "50-700 lb"))
        weeks = (req.target_date - self.today).days / 7
        if not 1 <= weeks <= 104:
            errors.append(FieldError("target_date", "1-104 weeks from today"))
        if not 0 <= req.workouts_per_week <= 7:
            errors.append(FieldError("workouts_per_week", "0-7"))
        return errors

    def set_goal(self, user_id: int, profile: Profile, req: GoalRequest) -> calc.GoalResult:
        errors = self.validate(req)
        if errors:
            raise ValidationError(errors)
        _, result = self.calculate(profile, req)
        self.saved[user_id] = result
        return result

    def calculate(self, profile: Profile, req: GoalRequest) -> tuple[int, calc.GoalResult]:
        """Maintenance calories plus the capped/floored daily goal for an already-valid request."""
        bmr = calc.bmr(profile.weight_kg, profile.height_cm, profile.age, profile.sex)
        maint = calc.maintenance(bmr, req.workouts_per_week)
        lb_change = req.target_weight_lb - profile.weight_kg * LB_PER_KG
        return maint, calc.daily_goal(maint, lb_change, (req.target_date - self.today).days)
