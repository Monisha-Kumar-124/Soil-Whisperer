"""WTForms for registration, login, profile updates, password changes, and settings."""

from __future__ import annotations

import re

from flask_wtf import FlaskForm
from wtforms import (
    BooleanField,
    FloatField,
    PasswordField,
    SelectField,
    StringField,
    SubmitField,
)
from wtforms.validators import (
    DataRequired,
    Email,
    EqualTo,
    Length,
    NumberRange,
    Optional,
    ValidationError,
)

from app.models import User

SOIL_TYPE_CHOICES = [
    ("Loamy", "Loamy"),
    ("Sandy Loam", "Sandy Loam"),
    ("Clayey", "Clayey"),
    ("Clay Loam", "Clay Loam"),
    ("Alluvial", "Alluvial"),
    ("Black", "Black (Regur)"),
    ("Red", "Red"),
]


def _validate_strong_password(_form, field) -> None:
    pwd = field.data or ""
    if len(pwd) < 8:
        raise ValidationError("Password must be at least 8 characters long.")
    if not re.search(r"[A-Za-z]", pwd) or not re.search(r"\d", pwd):
        raise ValidationError("Password must contain at least one letter and one number.")


def _validate_phone(_form, field) -> None:
    raw = (field.data or "").strip()
    digits = re.sub(r"[^\d]", "", raw)
    if len(digits) < 7 or len(digits) > 15:
        raise ValidationError("Please enter a valid phone number (7–15 digits).")


class RegistrationForm(FlaskForm):
    full_name = StringField("Full Name", validators=[DataRequired(), Length(min=2, max=120)])
    email = StringField("Email Address", validators=[DataRequired(), Email(), Length(max=255)])
    phone = StringField("Phone Number", validators=[DataRequired(), _validate_phone, Length(max=30)])
    password = PasswordField("Password", validators=[DataRequired(), _validate_strong_password])
    confirm_password = PasswordField(
        "Confirm Password",
        validators=[DataRequired(), EqualTo("password", message="Passwords must match.")],
    )
    location = StringField("Village / Town / City", validators=[DataRequired(), Length(min=2, max=160)])
    state = StringField("State", validators=[DataRequired(), Length(min=2, max=100)])
    district = StringField("District", validators=[DataRequired(), Length(min=2, max=100)])
    submit = SubmitField("Create Farmer Account")

    def validate_email(self, field) -> None:
        normalized = (field.data or "").strip().lower()
        if User.query.filter_by(email=normalized).first():
            raise ValidationError("An account with this email address is already registered.")


class LoginForm(FlaskForm):
    email = StringField("Email Address", validators=[DataRequired(), Email(), Length(max=255)])
    password = PasswordField("Password", validators=[DataRequired()])
    remember_me = BooleanField("Remember me")
    submit = SubmitField("Sign In")


class ProfileForm(FlaskForm):
    full_name = StringField("Full Name", validators=[DataRequired(), Length(min=2, max=120)])
    phone = StringField("Phone Number", validators=[DataRequired(), _validate_phone, Length(max=30)])
    location = StringField("Village / Town / City", validators=[DataRequired(), Length(min=2, max=160)])
    state = StringField("State", validators=[DataRequired(), Length(min=2, max=100)])
    district = StringField("District", validators=[DataRequired(), Length(min=2, max=100)])
    farm_size_acres = FloatField("Farm Size (Acres)", validators=[Optional(), NumberRange(min=0.05, max=100000)])
    primary_soil_type = SelectField("Primary Soil Type", choices=SOIL_TYPE_CHOICES, validators=[DataRequired()])
    submit = SubmitField("Save Profile Changes")


class ChangePasswordForm(FlaskForm):
    current_password = PasswordField("Current Password", validators=[DataRequired()])
    new_password = PasswordField("New Password", validators=[DataRequired(), _validate_strong_password])
    confirm_new_password = PasswordField(
        "Confirm New Password",
        validators=[DataRequired(), EqualTo("new_password", message="New passwords must match.")],
    )
    submit = SubmitField("Update Password")


class SettingsForm(FlaskForm):
    preferred_units = SelectField(
        "Measurement Units",
        choices=[("metric", "Metric (°C, mm, acres)"), ("imperial", "Imperial (°F, in, acres)")],
        validators=[DataRequired()],
    )
    notify_irrigation = BooleanField("Irrigation reminder alerts (in-app)")
    notify_weather = BooleanField("Weather & rainfall alerts (in-app)")
    notify_harvest = BooleanField("Upcoming harvest reminders (in-app)")
    notify_soil = BooleanField("Soil nutrient & pH warnings (in-app)")
    submit = SubmitField("Save Settings")
