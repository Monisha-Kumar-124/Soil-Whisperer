"""Security, authorization, cross-user isolation, and CSRF enforcement tests."""

from __future__ import annotations

from app import create_app
from app.extensions import db
from app.models import FarmerCrop, Notification
from tests.conftest import create_user

PROTECTED_ROUTES = [
    "/dashboard",
    "/dashboard/api/charts",
    "/agriculture/crop-recommendation",
    "/agriculture/soil-analysis",
    "/agriculture/smart-irrigation",
    "/agriculture/fertilizer-guide",
    "/agriculture/crop-rotation",
    "/agriculture/harvest-prediction",
    "/agriculture/weather",
    "/agriculture/history",
    "/agriculture/reports",
    "/agriculture/reports/export/pdf",
    "/agriculture/reports/export/csv/all",
    "/auth/profile",
    "/auth/settings",
]


def test_unauthorized_redirects_to_login(client):
    for route in PROTECTED_ROUTES:
        resp = client.get(route, follow_redirects=False)
        assert resp.status_code == 302, f"Expected 302 for {route}, got {resp.status_code}"
        assert "/auth/login" in resp.headers["Location"]


def test_cross_user_isolation(app, client):
    user_a = create_user(app, "a@farm.org", "PassA1234", "User A")
    user_b = create_user(app, "b@farm.org", "PassB1234", "User B")

    with app.app_context():
        crop_a = FarmerCrop(user_id=user_a.id, crop_name="Rice", field_name="Secret Plot A", status="active")
        note_a = Notification(user_id=user_a.id, category="soil", severity="warning", title="User A Alert", message="Private")
        db.session.add_all([crop_a, note_a])
        db.session.commit()
        crop_a_id = crop_a.id
        note_a_id = note_a.id

    client.post("/auth/login", data={"email": "b@farm.org", "password": "PassB1234"})

    # User B must not see User A's crop
    hist = client.get("/agriculture/history")
    assert b"Secret Plot A" not in hist.data

    # User B cannot delete or mutate User A's crop or notification
    assert client.post(f"/agriculture/crops/{crop_a_id}/delete").status_code == 404
    assert client.post(f"/agriculture/crops/{crop_a_id}/status", data={"status": "harvested"}).status_code == 404
    assert client.post(f"/dashboard/notifications/{note_a_id}/read").status_code == 404

    with app.app_context():
        assert db.session.get(FarmerCrop, crop_a_id) is not None
        assert db.session.get(Notification, note_a_id).is_read is False


def test_csrf_protection_enabled_in_development():
    dev_app = create_app("development")
    dev_app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///:memory:"
    assert dev_app.config["WTF_CSRF_ENABLED"] is True
    with dev_app.app_context():
        db.create_all()
        dev_client = dev_app.test_client()
        resp = dev_client.post("/auth/login", data={"email": "x@y.com", "password": "bad"})
        assert resp.status_code == 400
        db.drop_all()
