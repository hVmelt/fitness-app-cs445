from datetime import date, datetime, timezone

import pytest

from fitness.app import create_app

TODAY = date(2026, 12, 5)


@pytest.fixture
def app(tmp_path):
    return create_app({
        "TESTING": True,
        "DATABASE": str(tmp_path / "test.db"),
        "SECRET_KEY": "test",
        "TODAY": TODAY,
        "NOW": datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc),
    })


@pytest.fixture
def client(app):
    return app.test_client()


def signup(client, email="maya@example.com", password="password1"):
    return client.post("/api/users", json={"email": email, "password": password})


@pytest.fixture
def user(client):
    """A logged-in user with a profile: 165 cm, 74.8 kg, 24, female."""
    assert signup(client).status_code == 201
    r = client.put("/api/profile", json={"height_cm": 165, "weight_kg": 74.8, "age": 24, "sex": "female"})
    assert r.status_code == 200
    return client


def food_id(client, q):
    return client.get(f"/api/foods?q={q}").get_json()[0]["id"]
