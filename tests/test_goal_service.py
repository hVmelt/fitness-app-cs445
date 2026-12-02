"""Unit tests for GoalService (design milestone class, FR-7, UC-5)."""
from datetime import date, timedelta

import pytest

from fitness.goal_service import GoalRequest, GoalService, Profile, ValidationError

TODAY = date(2026, 12, 1)
PROFILE = Profile(weight_kg=74.8, height_cm=165, age=24, sex="female")


def request(weight_lb=150, days=70, workouts=3):
    return GoalRequest(weight_lb, TODAY + timedelta(days=days), workouts)


@pytest.mark.parametrize("tc, target_lb, valid", [
    ("TC-03 just below min", 49, False),
    ("TC-02 at min", 50, True),
    ("at max", 700, True),
    ("TC-04 just above max", 701, False),
])
def test_tc02_tc03_tc04_target_weight_boundaries(tc, target_lb, valid):
    # Arrange
    service = GoalService(TODAY)
    # Act
    errors = service.validate(request(weight_lb=target_lb))
    # Assert
    weight_errors = [e for e in errors if e.field == "target_weight"]
    assert (weight_errors == []) == valid, tc


def test_tc05_eight_workouts_per_week_is_rejected():
    # Arrange
    service = GoalService(TODAY)
    # Act
    errors = service.validate(request(workouts=8))
    # Assert
    assert [(e.field, e.allowed_range) for e in errors] == [("workouts_per_week", "0-7")]


def test_tc06_target_date_today_is_rejected_and_nothing_saved():
    # Arrange
    service = GoalService(TODAY)
    # Act / Assert
    with pytest.raises(ValidationError) as err:
        service.set_goal(1, PROFILE, request(days=0))
    assert err.value.errors[0].field == "target_date"
    assert service.saved == {}


def test_valid_goal_is_calculated_and_saved():
    # Arrange: 164.9 lb -> 150 lb in 70 days, 3 workouts/week (about 1.5 lb/week)
    service = GoalService(TODAY)
    # Act
    result = service.set_goal(1, PROFILE, request())
    # Assert
    assert result.daily_kcal == 1575
    assert service.saved[1] == result
