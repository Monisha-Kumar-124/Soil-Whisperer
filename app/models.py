"""Relational database models for Soil Whisperer.

Designed for SQLite local development and seamless migration to MySQL/PostgreSQL
via SQLAlchemy ORM and Alembic (Flask-Migrate).
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db, login_manager


def utcnow() -> datetime:
    """Return current UTC timestamp (naive for consistent SQLite sorting/comparison)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)
    last_login_at = db.Column(db.DateTime, nullable=True)

    profile = db.relationship("UserProfile", back_populates="user", uselist=False, cascade="all, delete-orphan")
    crops = db.relationship("FarmerCrop", back_populates="user", lazy="dynamic", cascade="all, delete-orphan")
    soil_analyses = db.relationship("SoilAnalysis", back_populates="user", lazy="dynamic", cascade="all, delete-orphan")
    crop_recommendations = db.relationship("CropRecommendationRecord", back_populates="user", lazy="dynamic", cascade="all, delete-orphan")
    irrigation_predictions = db.relationship("IrrigationPrediction", back_populates="user", lazy="dynamic", cascade="all, delete-orphan")
    irrigation_history = db.relationship("IrrigationHistory", back_populates="user", lazy="dynamic", cascade="all, delete-orphan")
    fertilizer_records = db.relationship("FertilizerRecord", back_populates="user", lazy="dynamic", cascade="all, delete-orphan")
    crop_rotations = db.relationship("CropRotation", back_populates="user", lazy="dynamic", cascade="all, delete-orphan")
    harvest_records = db.relationship("HarvestRecord", back_populates="user", lazy="dynamic", cascade="all, delete-orphan")
    notifications = db.relationship("Notification", back_populates="user", lazy="dynamic", cascade="all, delete-orphan")
    weather_history = db.relationship("WeatherHistory", back_populates="user", lazy="dynamic", cascade="all, delete-orphan")

    def set_password(self, raw_password: str) -> None:
        self.password_hash = generate_password_hash(raw_password, method="pbkdf2:sha256:600000")

    def check_password(self, raw_password: str) -> bool:
        return check_password_hash(self.password_hash, raw_password)

    def __repr__(self) -> str:
        return f"<User {self.email}>"


@login_manager.user_loader
def load_user(user_id: str) -> User | None:
    try:
        return db.session.get(User, int(user_id))
    except (TypeError, ValueError):
        return None


class UserProfile(db.Model):
    __tablename__ = "user_profiles"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    full_name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(30), nullable=False, default="")
    location = db.Column(db.String(160), nullable=False, default="")
    state = db.Column(db.String(100), nullable=False, default="")
    district = db.Column(db.String(100), nullable=False, default="")
    farm_size_acres = db.Column(db.Float, nullable=True)
    primary_soil_type = db.Column(db.String(60), nullable=False, default="Loamy")
    preferred_units = db.Column(db.String(20), nullable=False, default="metric")
    notify_irrigation = db.Column(db.Boolean, default=True, nullable=False)
    notify_weather = db.Column(db.Boolean, default=True, nullable=False)
    notify_harvest = db.Column(db.Boolean, default=True, nullable=False)
    notify_soil = db.Column(db.Boolean, default=True, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    user = db.relationship("User", back_populates="profile")

    @property
    def display_location(self) -> str:
        parts = [p.strip() for p in [self.location, self.district, self.state] if p and p.strip()]
        seen = []
        for p in parts:
            if p.lower() not in [s.lower() for s in seen]:
                seen.append(p)
        return ", ".join(seen) if seen else "Location not set"

    @property
    def weather_query_location(self) -> str:
        if self.location and self.location.strip():
            if self.state and self.state.strip() and self.state.strip().lower() not in self.location.lower():
                return f"{self.location.strip()}, {self.state.strip()}"
            return self.location.strip()
        if self.district and self.district.strip():
            return f"{self.district.strip()}, {self.state.strip()}" if self.state else self.district.strip()
        return self.state.strip() if self.state else ""


class FarmerCrop(db.Model):
    __tablename__ = "farmer_crops"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    crop_name = db.Column(db.String(80), nullable=False)
    variety = db.Column(db.String(100), nullable=False, default="")
    field_name = db.Column(db.String(100), nullable=False, default="Main Field")
    area_acres = db.Column(db.Float, nullable=True)
    sowing_date = db.Column(db.Date, nullable=True)
    expected_harvest_date = db.Column(db.Date, nullable=True)
    status = db.Column(db.String(30), nullable=False, default="active")  # active, harvested, planned
    notes = db.Column(db.Text, nullable=False, default="")
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    user = db.relationship("User", back_populates="crops")


class SoilAnalysis(db.Model):
    __tablename__ = "soil_analyses"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    data_source = db.Column(db.String(40), nullable=False, default="manual_lab_test")  # manual_lab_test, iot_sensor, demo_sample
    nitrogen = db.Column(db.Float, nullable=False)
    phosphorus = db.Column(db.Float, nullable=False)
    potassium = db.Column(db.Float, nullable=False)
    ph = db.Column(db.Float, nullable=False)
    moisture = db.Column(db.Float, nullable=False)
    temperature = db.Column(db.Float, nullable=False)
    organic_carbon = db.Column(db.Float, nullable=True)
    soil_type = db.Column(db.String(60), nullable=False, default="Loamy")
    health_score = db.Column(db.Float, nullable=False)
    health_status = db.Column(db.String(40), nullable=False)
    deficiencies_json = db.Column(db.Text, nullable=False, default="[]")
    recommendations_json = db.Column(db.Text, nullable=False, default="[]")
    suitable_crops_json = db.Column(db.Text, nullable=False, default="[]")
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False, index=True)

    user = db.relationship("User", back_populates="soil_analyses")

    @property
    def deficiencies(self) -> list:
        return json.loads(self.deficiencies_json or "[]")

    @property
    def recommendations(self) -> list:
        return json.loads(self.recommendations_json or "[]")

    @property
    def suitable_crops(self) -> list:
        return json.loads(self.suitable_crops_json or "[]")

    @property
    def data_source_label(self) -> str:
        return {
            "manual_lab_test": "Manual Lab Test",
            "iot_sensor": "IoT Sensor Reading",
            "demo_sample": "Demonstration Sample",
        }.get(self.data_source, self.data_source)


class CropRecommendationRecord(db.Model):
    __tablename__ = "crop_recommendations"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    nitrogen = db.Column(db.Float, nullable=False)
    phosphorus = db.Column(db.Float, nullable=False)
    potassium = db.Column(db.Float, nullable=False)
    ph = db.Column(db.Float, nullable=False)
    temperature = db.Column(db.Float, nullable=False)
    humidity = db.Column(db.Float, nullable=False)
    rainfall = db.Column(db.Float, nullable=False)
    soil_type = db.Column(db.String(60), nullable=False, default="Loamy")
    location = db.Column(db.String(160), nullable=False, default="")
    top_crop = db.Column(db.String(80), nullable=False)
    top_confidence = db.Column(db.Float, nullable=True)
    recommendations_json = db.Column(db.Text, nullable=False, default="[]")
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False, index=True)

    user = db.relationship("User", back_populates="crop_recommendations")

    @property
    def recommendations(self) -> list:
        return json.loads(self.recommendations_json or "[]")


class IrrigationPrediction(db.Model):
    __tablename__ = "irrigation_predictions"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    crop_name = db.Column(db.String(80), nullable=False)
    soil_moisture = db.Column(db.Float, nullable=False)
    expected_moisture = db.Column(db.Float, nullable=False)
    temperature = db.Column(db.Float, nullable=False)
    rainfall = db.Column(db.Float, nullable=False)
    humidity = db.Column(db.Float, nullable=False)
    days_since_last_irrigation = db.Column(db.Integer, nullable=False)
    soil_type = db.Column(db.String(60), nullable=False, default="Loamy")
    eto_mm_day = db.Column(db.Float, nullable=False)
    watering_required = db.Column(db.Boolean, nullable=False)
    confidence = db.Column(db.Float, nullable=True)
    recommended_water_mm = db.Column(db.Float, nullable=False, default=0.0)
    suggested_time = db.Column(db.String(100), nullable=False)
    reason = db.Column(db.Text, nullable=False)
    weather_source = db.Column(db.String(80), nullable=False, default="manual_entry")
    warning_message = db.Column(db.Text, nullable=False, default="")
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False, index=True)

    user = db.relationship("User", back_populates="irrigation_predictions")
    actions = db.relationship("IrrigationHistory", back_populates="prediction", lazy="dynamic")


class IrrigationHistory(db.Model):
    __tablename__ = "irrigation_history"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    prediction_id = db.Column(db.Integer, db.ForeignKey("irrigation_predictions.id", ondelete="SET NULL"), nullable=True)
    crop_name = db.Column(db.String(80), nullable=False)
    action_taken = db.Column(db.String(40), nullable=False)  # irrigated, skipped, delayed, rain_covered
    water_applied_mm = db.Column(db.Float, nullable=True, default=0.0)
    duration_minutes = db.Column(db.Integer, nullable=True, default=0)
    notes = db.Column(db.Text, nullable=False, default="")
    irrigated_at = db.Column(db.DateTime, default=utcnow, nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    user = db.relationship("User", back_populates="irrigation_history")
    prediction = db.relationship("IrrigationPrediction", back_populates="actions")


class FertilizerRecord(db.Model):
    __tablename__ = "fertilizer_records"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    crop_name = db.Column(db.String(80), nullable=False)
    growth_stage = db.Column(db.String(60), nullable=False, default="Vegetative")
    nitrogen = db.Column(db.Float, nullable=False)
    phosphorus = db.Column(db.Float, nullable=False)
    potassium = db.Column(db.Float, nullable=False)
    ph = db.Column(db.Float, nullable=False)
    has_lab_test = db.Column(db.Boolean, default=False, nullable=False)
    recommended_category = db.Column(db.String(200), nullable=False)
    nutrient_status_json = db.Column(db.Text, nullable=False, default="{}")
    reason = db.Column(db.Text, nullable=False)
    guidance = db.Column(db.Text, nullable=False)
    precautions = db.Column(db.Text, nullable=False)
    applied_date = db.Column(db.Date, nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False, index=True)

    user = db.relationship("User", back_populates="fertilizer_records")

    @property
    def nutrient_status(self) -> dict:
        return json.loads(self.nutrient_status_json or "{}")


class CropRotation(db.Model):
    __tablename__ = "crop_rotations"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    current_crop = db.Column(db.String(80), nullable=False)
    current_family = db.Column(db.String(80), nullable=False, default="")
    next_crop = db.Column(db.String(80), nullable=False)
    next_family = db.Column(db.String(80), nullable=False, default="")
    season = db.Column(db.String(40), nullable=False, default="Next Season")
    planned_start_date = db.Column(db.Date, nullable=True)
    rotation_benefits = db.Column(db.Text, nullable=False)
    notes = db.Column(db.Text, nullable=False, default="")
    status = db.Column(db.String(30), nullable=False, default="planned")
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    user = db.relationship("User", back_populates="crop_rotations")


class HarvestRecord(db.Model):
    __tablename__ = "harvest_records"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    crop_name = db.Column(db.String(80), nullable=False)
    variety = db.Column(db.String(100), nullable=False, default="")
    location = db.Column(db.String(160), nullable=False, default="")
    sowing_date = db.Column(db.Date, nullable=False)
    estimated_min_days = db.Column(db.Integer, nullable=False)
    estimated_max_days = db.Column(db.Integer, nullable=False)
    expected_harvest_date = db.Column(db.Date, nullable=False)
    current_stage = db.Column(db.String(60), nullable=False)
    days_remaining = db.Column(db.Integer, nullable=False)
    growing_conditions = db.Column(db.String(40), nullable=False, default="normal")
    readiness_guidance = db.Column(db.Text, nullable=False)
    actual_harvest_date = db.Column(db.Date, nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    user = db.relationship("User", back_populates="harvest_records")


class Notification(db.Model):
    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    category = db.Column(db.String(40), nullable=False, default="general")  # irrigation, weather, harvest, soil, general
    severity = db.Column(db.String(20), nullable=False, default="info")  # info, warning, alert
    title = db.Column(db.String(140), nullable=False)
    message = db.Column(db.Text, nullable=False)
    link_url = db.Column(db.String(255), nullable=True)
    is_read = db.Column(db.Boolean, default=False, nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False, index=True)

    user = db.relationship("User", back_populates="notifications")


class WeatherHistory(db.Model):
    __tablename__ = "weather_history"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    location = db.Column(db.String(160), nullable=False)
    temperature = db.Column(db.Float, nullable=False)
    humidity = db.Column(db.Float, nullable=False)
    rainfall = db.Column(db.Float, nullable=False, default=0.0)
    wind_speed = db.Column(db.Float, nullable=False, default=0.0)
    condition = db.Column(db.String(120), nullable=False, default="")
    source = db.Column(db.String(60), nullable=False)
    fetched_at = db.Column(db.DateTime, default=utcnow, nullable=False, index=True)

    user = db.relationship("User", back_populates="weather_history")
