"""Integration tests: Flask API + SQLite together (FR-1 to FR-19, NFR-3, NFR-4, NFR-7, NFR-9)."""
from datetime import timedelta

import pytest

from conftest import TODAY, food_id, signup
from fitness.db import get_db


# ---------- accounts (FR-1, FR-2, FR-3, NFR-3) ----------
def test_signup_stores_bcrypt_hash_not_plaintext(app, client):
    # Arrange / Act
    r = signup(client)
    # Assert
    assert r.status_code == 201
    with app.app_context():
        stored = get_db().execute("SELECT password_hash FROM users").fetchone()[0]
    assert stored.startswith("$2") and "password1" not in stored


def test_duplicate_email_is_rejected(client):
    signup(client)
    r = signup(client, email="MAYA@example.com")
    assert r.status_code == 409
    assert r.get_json()["error"] == "An account with this email already exists"


@pytest.mark.parametrize("password, status", [("1234567", 422), ("12345678", 201)])
def test_password_length_boundary(client, password, status):
    assert signup(client, password=password).status_code == status


def test_wrong_password_gives_generic_message(client):
    signup(client)
    client.delete("/api/sessions")
    r = client.post("/api/sessions", json={"email": "maya@example.com", "password": "wrong-pass"})
    unknown = client.post("/api/sessions", json={"email": "nobody@example.com", "password": "x"})
    assert r.status_code == unknown.status_code == 401
    assert r.get_json()["error"] == unknown.get_json()["error"] == "Email or password is incorrect"


def test_account_locks_after_10_failed_logins(client):
    signup(client)
    client.delete("/api/sessions")
    bad = {"email": "maya@example.com", "password": "wrong-pass"}
    codes = [client.post("/api/sessions", json=bad).status_code for _ in range(10)]
    assert codes[:9] == [401] * 9 and codes[9] == 423
    # even the right password is refused while locked
    r = client.post("/api/sessions", json={"email": "maya@example.com", "password": "password1"})
    assert r.status_code == 423
    assert "15 minutes" in r.get_json()["error"]


def test_lock_expires_after_15_minutes(app, client):
    signup(client)
    client.delete("/api/sessions")
    for _ in range(10):
        client.post("/api/sessions", json={"email": "maya@example.com", "password": "nope-nope"})
    app.config["NOW"] = app.config["NOW"] + timedelta(minutes=16)
    r = client.post("/api/sessions", json={"email": "maya@example.com", "password": "password1"})
    assert r.status_code == 200


def test_logout_then_protected_route_is_401(user):
    assert user.delete("/api/sessions").status_code == 204
    assert user.get("/api/summary").status_code == 401


def test_password_reset_flow(app, client):
    signup(client)
    client.delete("/api/sessions")
    r = client.post("/api/password-reset", json={"email": "maya@example.com"})
    unknown = client.post("/api/password-reset", json={"email": "nobody@example.com"})
    assert r.get_json() == unknown.get_json()          # never reveals which emails exist
    outbox = app.extensions["email"].outbox
    assert len(outbox) == 1
    token = outbox[0]["link"].split("token=")[1]
    assert client.post("/api/password-reset/confirm", json={"token": token, "password": "short"}).status_code == 422
    assert client.post("/api/password-reset/confirm", json={"token": token, "password": "brand-new-pass"}).status_code == 200
    assert client.post("/api/sessions", json={"email": "maya@example.com", "password": "brand-new-pass"}).status_code == 200
    # a used link stops working
    assert client.post("/api/password-reset/confirm", json={"token": token, "password": "another-pass"}).status_code == 400


def test_expired_reset_link_is_rejected(app, client):
    signup(client)
    client.post("/api/password-reset", json={"email": "maya@example.com"})
    token = app.extensions["email"].outbox[0]["link"].split("token=")[1]
    app.config["NOW"] = app.config["NOW"] + timedelta(hours=2)
    r = client.post("/api/password-reset/confirm", json={"token": token, "password": "brand-new-pass"})
    assert r.status_code == 400 and "expired" in r.get_json()["error"]


# ---------- profile + settings (FR-4, FR-5) ----------
@pytest.mark.parametrize("field, value", [("age", 17), ("age", 101), ("weight_kg", 22), ("height_cm", 300), ("sex", "x")])
def test_profile_rejects_out_of_range(user, field, value):
    body = {"height_cm": 165, "weight_kg": 74.8, "age": 24, "sex": "female", field: value}
    r = user.put("/api/profile", json=body)
    assert r.status_code == 422
    assert r.get_json()["errors"][0]["field"] == field


def test_settings_toggle_units_and_theme(user):
    r = user.put("/api/settings", json={"units": "metric", "theme": "dark"})
    assert r.get_json() == {"email": "maya@example.com", "units": "metric", "theme": "dark"}
    assert user.put("/api/settings", json={"units": "stones"}).status_code == 422


# ---------- goal (FR-6 to FR-10) ----------
def goal(client, target_kg, days, workouts=3):
    return client.post("/api/goals", json={"target_weight_kg": target_kg,
                                           "target_date": (TODAY + timedelta(days=days)).isoformat(),
                                           "workouts_per_week": workouts})


def test_goal_needs_profile(client):
    signup(client)
    assert goal(client, 68, 70).status_code == 409


def test_goal_is_calculated_and_current(user):
    r = goal(user, 68, 70)
    body = r.get_json()
    assert r.status_code == 201
    assert body["maintenance_kcal"] == 2320
    assert not body["cap_applied"] and not body["floor_applied"]
    assert user.get("/api/goals/current").get_json()["id"] == body["id"]


def test_goal_too_fast_is_capped_with_safe_date(user):
    body = goal(user, 60, 21).get_json()      # ~32 lb in 3 weeks
    assert body["cap_applied"]
    assert body["earliest_safe_date"] > (TODAY + timedelta(days=21)).isoformat()
    assert body["notices"]


def test_goal_floor(app, client):
    signup(client)
    client.put("/api/profile", json={"height_cm": 150, "weight_kg": 50, "age": 60, "sex": "female"})
    body = goal(client, 45, 70, workouts=0).get_json()
    assert body["daily_goal_kcal"] == 1200 and body["floor_applied"]


@pytest.mark.parametrize("target_kg, days, workouts, field", [
    (22, 70, 3, "target_weight_kg"), (68, 0, 3, "target_date"), (68, 800, 3, "target_date"), (68, 70, 8, "workouts_per_week"),
])
def test_goal_input_validation(user, target_kg, days, workouts, field):
    r = goal(user, target_kg, days, workouts)
    assert r.status_code == 422
    assert r.get_json()["errors"][0]["field"] == field


# ---------- foods + entries (FR-11 to FR-14, FR-17) ----------
def test_food_search_needs_two_letters_and_caps_at_20(user):
    assert user.get("/api/foods?q=c").get_json() == []
    results = user.get("/api/foods?q=ch").get_json()
    assert 0 < len(results) <= 20
    assert user.get("/api/foods?q=chick").get_json()[0]["name"].lower().startswith("chick")


def test_reference_data_loaded_from_csv(app):
    with app.app_context():
        assert get_db().execute("SELECT COUNT(*) FROM foods").fetchone()[0] == 67
        assert get_db().execute("SELECT COUNT(*) FROM exercises").fetchone()[0] == 26


def test_log_food_multiplies_by_servings(user):
    fid = food_id(user, "Chicken breast")
    r = user.post("/api/entries", json={"kind": "food", "food_id": fid, "servings": 1.5})
    assert r.status_code == 201
    assert r.get_json()["kcal"] == 210 and r.get_json()["protein"] == 39.6


@pytest.mark.parametrize("servings, status", [(0, 422), (0.25, 201), (20, 201), (20.25, 422), (1.3, 422)])
def test_servings_boundaries(user, servings, status):
    fid = food_id(user, "Apple")
    assert user.post("/api/entries", json={"kind": "food", "food_id": fid, "servings": servings}).status_code == status


def test_quick_macros_kcal(user):
    r = user.post("/api/entries", json={"kind": "quick", "protein": 10, "carbs": 20, "fat": 5})
    assert r.get_json()["kcal"] == 165 and r.get_json()["label"] == "Quick macros"


def test_custom_food_limit_and_privacy(user, client):
    over = user.post("/api/foods", json={"name": "Giant cake", "serving": "1 cake", "kcal": 10001})
    ok = user.post("/api/foods", json={"name": "Cafe pumpkin muffin", "serving": "1 muffin", "kcal": 10000})
    assert over.status_code == 422 and ok.status_code == 201
    assert user.get("/api/foods?q=cafe pumpkin").get_json()[0]["custom"] is True
    user.delete("/api/sessions")
    signup(client, email="other@example.com")
    assert all(not f["custom"] for f in client.get("/api/foods?q=pumpkin").get_json())


def test_exercise_burn_uses_met_and_weight(user):
    ex = user.get("/api/exercises?q=Running (5").get_json()[0]
    r = user.post("/api/entries", json={"kind": "exercise", "exercise_id": ex["id"], "minutes": 30})
    assert r.get_json()["kcal"] == round(8.3 * 74.8 * 0.5)
    assert user.post("/api/entries", json={"kind": "exercise", "exercise_id": ex["id"], "minutes": 601}).status_code == 422


def test_edit_and_delete_today(user):
    fid = food_id(user, "Apple")
    eid = user.post("/api/entries", json={"kind": "food", "food_id": fid, "servings": 1}).get_json()["id"]
    assert user.put(f"/api/entries/{eid}", json={"amount": 2}).get_json()["kcal"] == 190
    assert user.delete(f"/api/entries/{eid}").status_code == 204
    assert user.get("/api/entries").get_json() == []


def test_entries_older_than_7_days_are_locked(app, user):
    fid = food_id(user, "Apple")
    old = (TODAY - timedelta(days=8)).isoformat()
    assert user.post("/api/entries", json={"kind": "food", "food_id": fid, "servings": 1, "date": old}).status_code == 422
    seven = (TODAY - timedelta(days=7)).isoformat()
    eid = user.post("/api/entries", json={"kind": "food", "food_id": fid, "servings": 1, "date": seven}).get_json()["id"]
    app.config["TODAY"] = TODAY + timedelta(days=1)          # now it is 8 days old
    assert user.put(f"/api/entries/{eid}", json={"amount": 2}).status_code == 422
    assert user.delete(f"/api/entries/{eid}").status_code == 422


def test_other_users_entry_is_403(user, client):
    fid = food_id(user, "Apple")
    eid = user.post("/api/entries", json={"kind": "food", "food_id": fid, "servings": 1}).get_json()["id"]
    user.delete("/api/sessions")
    signup(client, email="other@example.com")
    assert client.put(f"/api/entries/{eid}", json={"amount": 2}).status_code == 403
    assert client.delete(f"/api/entries/{eid}").status_code == 403
    assert client.get("/api/summary").get_json()["entries"] == []


# ---------- recipes (FR-15, FR-16) ----------
def make_recipe(client, portions=4):
    items = [{"food_id": food_id(client, "Ground turkey"), "servings": 4},
             {"food_id": food_id(client, "Kidney beans"), "servings": 2}]
    return client.post("/api/recipes", json={"name": "Turkey chili", "portions": portions, "items": items})


def test_recipe_per_portion_and_log(user):
    r = make_recipe(user)
    assert r.status_code == 201
    rec = r.get_json()
    assert rec["per_portion"]["kcal"] == round((181 * 4 + 109 * 2) / 4)
    entry = user.post(f"/api/recipes/{rec['id']}/log", json={"portions": 1.5}).get_json()
    assert entry["kind"] == "recipe" and entry["kcal"] == round((181 * 4 + 109 * 2) / 4 * 1.5)


def test_recipe_needs_two_ingredients_and_valid_portions(user):
    one = user.post("/api/recipes", json={"name": "Solo", "portions": 2,
                                          "items": [{"food_id": food_id(user, "Apple"), "servings": 1}]})
    assert one.status_code == 422
    assert make_recipe(user, portions=51).status_code == 422


def test_editing_recipe_does_not_change_logged_entries(user):
    rec = make_recipe(user).get_json()
    entry = user.post(f"/api/recipes/{rec['id']}/log", json={"portions": 1}).get_json()
    items = [{"food_id": food_id(user, "Apple"), "servings": 1}, {"food_id": food_id(user, "Banana"), "servings": 1}]
    user.put(f"/api/recipes/{rec['id']}", json={"name": "Fruit", "portions": 1, "items": items})
    user.delete(f"/api/recipes/{rec['id']}")
    assert user.get("/api/entries").get_json()[0]["kcal"] == entry["kcal"]


# ---------- summary + history (FR-18, FR-19) ----------
def test_summary_does_not_add_exercise_back(user):
    goal_kcal = goal(user, 68, 70).get_json()["daily_goal_kcal"]
    user.post("/api/entries", json={"kind": "food", "food_id": food_id(user, "Pepperoni"), "servings": 2})
    ex = user.get("/api/exercises?q=Yoga").get_json()[0]
    user.post("/api/entries", json={"kind": "exercise", "exercise_id": ex["id"], "minutes": 60})
    s = user.get("/api/summary").get_json()
    assert s["eaten_kcal"] == 596 and s["burned_kcal"] > 0
    assert s["remaining_kcal"] == goal_kcal - 596


def test_summary_shows_over_by(user):
    goal(user, 68, 70)
    user.post("/api/entries", json={"kind": "food", "food_id": food_id(user, "Pepperoni"), "servings": 20})
    s = user.get("/api/summary").get_json()
    assert s["remaining_kcal"] < 0 and s["over_by_kcal"] == -s["remaining_kcal"]


@pytest.mark.parametrize("days_ago, status", [(30, 200), (31, 422), (-1, 422)])
def test_history_window_is_30_days(user, days_ago, status):
    d = (TODAY - timedelta(days=days_ago)).isoformat()
    assert user.get(f"/api/summary?date={d}").status_code == status


def test_index_page_is_served(client):
    r = client.get("/")
    assert r.status_code == 200 and b"Fitness App" in r.data
