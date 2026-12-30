"""Authentication, registration validation, password hashing, and profile tests."""

from __future__ import annotations

from app.models import User


def test_registration_success_and_password_hashed(app, client):
    resp = client.post(
        "/auth/register",
        data={
            "full_name": "Priya Nair",
            "email": "priya@farm.org",
            "phone": "+919876543210",
            "password": "StrongPassword1",
            "confirm_password": "StrongPassword1",
            "location": "Villupuram",
            "district": "Villupuram",
            "state": "Tamil Nadu",
        },
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert "/auth/login" in resp.headers["Location"]

    with app.app_context():
        user = User.query.filter_by(email="priya@farm.org").first()
        assert user is not None
        assert user.password_hash != "StrongPassword1"
        assert user.check_password("StrongPassword1")
        assert not user.check_password("WrongPass1")
        assert user.profile.full_name == "Priya Nair"


def test_duplicate_email_prevented(app, client):
    payload = {
        "full_name": "First User",
        "email": "dup@farm.org",
        "phone": "9876543210",
        "password": "StrongPassword1",
        "confirm_password": "StrongPassword1",
        "location": "Madurai",
        "district": "Madurai",
        "state": "Tamil Nadu",
    }
    assert client.post("/auth/register", data=payload).status_code == 302
    resp = client.post("/auth/register", data=payload)
    assert resp.status_code == 200
    assert b"already registered" in resp.data


def test_weak_password_and_mismatch_rejected(client):
    resp = client.post(
        "/auth/register",
        data={
            "full_name": "Weak User",
            "email": "weak@farm.org",
            "phone": "9876543210",
            "password": "short",
            "confirm_password": "mismatch",
            "location": "Salem",
            "district": "Salem",
            "state": "Tamil Nadu",
        },
    )
    assert resp.status_code == 200
    assert b"at least 8 characters" in resp.data or b"Passwords must match" in resp.data


def test_login_invalid_and_valid_and_logout(app, client):
    from tests.conftest import create_user

    create_user(app, "login@farm.org", "GoodPass99")

    bad = client.post(
        "/auth/login",
        data={"email": "login@farm.org", "password": "WrongPassword1"},
        follow_redirects=True,
    )
    assert b"Invalid email address or password" in bad.data

    ok = client.post(
        "/auth/login",
        data={"email": "login@farm.org", "password": "GoodPass99", "remember_me": "y"},
        follow_redirects=True,
    )
    assert ok.status_code == 200
    assert b"Farmer Dashboard" in ok.data

    out = client.post("/auth/logout", follow_redirects=True)
    assert out.status_code == 200
    assert b"signed out securely" in out.data


def test_profile_update_and_password_change(app, auth_client):
    upd = auth_client.post(
        "/auth/profile",
        data={
            "action": "update_profile",
            "full_name": "Farmer A Updated",
            "phone": "9988776655",
            "location": "Thanjavur",
            "district": "Thanjavur",
            "state": "Tamil Nadu",
            "farm_size_acres": "5.5",
            "primary_soil_type": "Alluvial",
        },
        follow_redirects=True,
    )
    assert upd.status_code == 200
    assert b"Profile details updated successfully" in upd.data

    pwd = auth_client.post(
        "/auth/profile",
        data={
            "action": "change_password",
            "current_password": "FarmPass123",
            "new_password": "NewFarmPass456",
            "confirm_new_password": "NewFarmPass456",
        },
        follow_redirects=True,
    )
    assert pwd.status_code == 200
    assert b"Password updated successfully" in pwd.data

    with app.app_context():
        u = User.query.filter_by(email="farmer_a@example.com").first()
        assert u.check_password("NewFarmPass456")
        assert u.profile.primary_soil_type == "Alluvial"
