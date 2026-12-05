"""Small helpers shared by the API modules."""
from datetime import date, timedelta

from flask import current_app, jsonify

LB_PER_KG = 2.20462
CM_PER_IN = 2.54

# FR-4 ranges, stored in metric
WEIGHT_KG = (50 / LB_PER_KG, 700 / LB_PER_KG)
HEIGHT_CM = (48 * CM_PER_IN, 96 * CM_PER_IN)
AGE = (18, 100)

EDIT_WINDOW_DAYS = 7     # FR-14
HISTORY_DAYS = 30        # FR-19


class ApiError(Exception):
    """Raised anywhere in a request; the app turns it into a JSON response."""

    def __init__(self, status: int, message: str, errors=None):
        super().__init__(message)
        self.status, self.message, self.errors = status, message, errors or []

    def response(self):
        body = {"error": self.message}
        if self.errors:
            body["errors"] = self.errors
        return jsonify(body), self.status


def today() -> date:
    """Server 'today'; tests can pin it with app.config['TODAY']."""
    return current_app.config.get("TODAY") or date.today()


def parse_day(value, field="date") -> date:
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise ApiError(422, "Invalid date", [{"field": field, "message": "Use YYYY-MM-DD"}])


def number(body: dict, field: str, lo: float, hi: float, label: str, errors: list, required=True, integer=False):
    """Read a number from a JSON body and range-check it, collecting field errors."""
    raw = body.get(field)
    if raw is None or raw == "":
        if required:
            errors.append({"field": field, "message": f"Required ({label})"})
        return None
    try:
        val = int(raw) if integer and float(raw).is_integer() else float(raw)
        if integer and not float(raw).is_integer():
            raise ValueError
    except (TypeError, ValueError):
        errors.append({"field": field, "message": f"Enter a number ({label})"})
        return None
    if not lo <= val <= hi:
        errors.append({"field": field, "message": f"Allowed range: {label}"})
        return None
    return val


def in_edit_window(day: date) -> bool:
    return today() - timedelta(days=EDIT_WINDOW_DAYS) <= day <= today()
