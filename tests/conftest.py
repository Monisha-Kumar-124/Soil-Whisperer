"""Shared pytest fixtures for Soil Whisperer tests."""

from __future__ import annotations

import pytest

from app import create_app
from app.extensions import db
from app.models import User, UserProfile
from app.services.weather_service import clear_weather_cache


@pytest.fixture
def app():
    clear_weather_cache()
    application = create_app("testing")
    with application.app_context():
        db.create_all()
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


def create_user(app, email: str, password: str = "FarmPass123", name: str = "Test Farmer", location: str = "Puducherry") -> User:
    with app.app_context():
        user = User(email=email.lower())
        user.set_password(password)
        db.session.add(user)
        db.session.flush()
        profile = UserProfile(
            user_id=user.id,
            full_name=name,
            phone="9876543210",
            location=location,
            state="Puducherry",
            district="Puducherry",
            primary_soil_type="Loamy",
        )
        db.session.add(profile)
        db.session.commit()
        db.session.refresh(user)
        return user


@pytest.fixture
def auth_client(app, client):
    create_user(app, "farmer_a@example.com", "FarmPass123", "Farmer A")
    resp = client.post(
        "/auth/login",
        data={"email": "farmer_a@example.com", "password": "FarmPass123"},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    return client
