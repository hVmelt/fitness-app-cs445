"""Unit tests for CalorieCalculator (design milestone class, FR-6, FR-8-FR-10)."""
import pytest

from fitness import calorie_calculator as calc


def test_tc01_maintenance_for_female_24_three_workouts_is_2320():
    # Arrange
    weight_kg, height_cm, age, sex, workouts = 74.8, 165, 24, "female", 3
    # Act
    bmr = calc.bmr(weight_kg, height_cm, age, sex)
    result = calc.maintenance(bmr, workouts)
    # Assert
    assert bmr == pytest.approx(1498.25)
    assert result == 2320


@pytest.mark.parametrize("workouts, expected", [
    (0, 1.2), (1, 1.375), (2, 1.375), (3, 1.55), (5, 1.55), (6, 1.725), (7, 1.725),
])
def test_activity_factor_boundaries_match_fr6_table(workouts, expected):
    # Arrange: workouts and expected factor come from the table above
    # Act
    factor = calc.activity_factor(workouts)
    # Assert
    assert factor == expected


@pytest.mark.parametrize("workouts", [-1, 8])
def test_activity_factor_rejects_values_outside_0_to_7(workouts):
    # Arrange: an out-of-range workout count
    # Act / Assert
    with pytest.raises(ValueError):
        calc.activity_factor(workouts)


def test_tc07_weight_gain_adds_to_maintenance():
    # Arrange: gain 5 lb in 70 days
    maint, lb_change, days = 2000, 5, 70
    # Act
    result = calc.daily_goal(maint, lb_change, days)
    # Assert
    assert result.daily_kcal == 2250
    assert not result.cap_applied and not result.floor_applied


def test_tc08_loss_faster_than_2lb_per_week_is_capped():
    # Arrange: lose 15 lb in 35 days = 3 lb/week
    maint, lb_change, days = 2800, -15, 35
    # Act
    result = calc.daily_goal(maint, lb_change, days)
    # Assert
    assert result.daily_kcal == 1800
    assert result.cap_applied
    assert result.earliest_safe_days == 53


def test_tc09_goal_below_1200_is_raised_to_floor():
    # Arrange: lose 10 lb in 70 days from a 1500 kcal maintenance
    maint, lb_change, days = 1500, -10, 70
    # Act
    result = calc.daily_goal(maint, lb_change, days)
    # Assert
    assert result.daily_kcal == 1200
    assert result.floor_applied


def test_loss_within_limits_uses_formula_unchanged():
    # Arrange: lose 10 lb in 70 days = 1 lb/week
    maint, lb_change, days = 2000, -10, 70
    # Act
    result = calc.daily_goal(maint, lb_change, days)
    # Assert
    assert result.daily_kcal == 1500
    assert not result.cap_applied and not result.floor_applied


def test_exercise_kcal_is_met_times_kg_times_hours():
    # Arrange: MET 8.3 running, 74.8 kg, 30 minutes
    met, kg, minutes = 8.3, 74.8, 30
    # Act
    burned = calc.exercise_kcal(met, kg, minutes)
    # Assert
    assert burned == 310
