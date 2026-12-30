"""Authentication, user profile, and settings routes."""

from __future__ import annotations

from urllib.parse import urljoin, urlparse

from flask import flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from app.auth import auth_bp
from app.auth.forms import (
    ChangePasswordForm,
    LoginForm,
    ProfileForm,
    RegistrationForm,
    SettingsForm,
)
from app.extensions import db
from app.models import FarmerCrop, Notification, User, UserProfile, utcnow
from app.services.soil_service import load_crop_catalog
from app.services.weather_service import get_weather_provider_status


def _is_safe_redirect_url(target: str | None) -> bool:
    if not target:
        return False
    ref_url = urlparse(request.host_url)
    test_url = urlparse(urljoin(request.host_url, target))
    return test_url.scheme in ("http", "https") and ref_url.netloc == test_url.netloc


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))

    form = RegistrationForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        user = User(email=email)
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.flush()

        profile = UserProfile(
            user_id=user.id,
            full_name=form.full_name.data.strip(),
            phone=form.phone.data.strip(),
            location=form.location.data.strip(),
            state=form.state.data.strip(),
            district=form.district.data.strip(),
        )
        db.session.add(profile)
        db.session.add(
            Notification(
                user_id=user.id,
                category="general",
                severity="info",
                title="Welcome to Soil Whisperer",
                message="Start by running a Soil Analysis or Crop Recommendation to personalize your dashboard insights.",
                link_url=url_for("agriculture.soil_analysis"),
            )
        )
        db.session.commit()

        flash("Account created successfully. Please sign in with your email and password.", "success")
        return redirect(url_for("auth.login"))

    return render_template("auth/register.html", form=form)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))

    form = LoginForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        user = User.query.filter_by(email=email).first()
        if user and user.is_active and user.check_password(form.password.data):
            user.last_login_at = utcnow()
            db.session.commit()
            login_user(user, remember=bool(form.remember_me.data))
            flash("Welcome back to Soil Whisperer.", "success")

            next_page = request.args.get("next")
            if _is_safe_redirect_url(next_page):
                return redirect(next_page)
            return redirect(url_for("dashboard.index"))

        flash("Invalid email address or password. Please try again.", "danger")

    return render_template("auth/login.html", form=form)


@auth_bp.route("/logout", methods=["POST", "GET"])
@login_required
def logout():
    logout_user()
    flash("You have been signed out securely.", "info")
    return redirect(url_for("auth.login"))


@auth_bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    user_profile = current_user.profile
    if user_profile is None:
        user_profile = UserProfile(user_id=current_user.id, full_name=current_user.email.split("@")[0])
        db.session.add(user_profile)
        db.session.commit()

    profile_form = ProfileForm(obj=user_profile)
    password_form = ChangePasswordForm()

    action = request.form.get("action", "")
    if request.method == "POST":
        if action == "update_profile" and profile_form.validate_on_submit():
            user_profile.full_name = profile_form.full_name.data.strip()
            user_profile.phone = profile_form.phone.data.strip()
            user_profile.location = profile_form.location.data.strip()
            user_profile.state = profile_form.state.data.strip()
            user_profile.district = profile_form.district.data.strip()
            user_profile.farm_size_acres = profile_form.farm_size_acres.data
            user_profile.primary_soil_type = profile_form.primary_soil_type.data
            db.session.commit()
            flash("Profile details updated successfully.", "success")
            return redirect(url_for("auth.profile"))

        if action == "change_password" and password_form.validate_on_submit():
            if not current_user.check_password(password_form.current_password.data):
                flash("Your current password is incorrect.", "danger")
            else:
                current_user.set_password(password_form.new_password.data)
                db.session.commit()
                flash("Password updated successfully.", "success")
                return redirect(url_for("auth.profile"))

    crops = FarmerCrop.query.filter_by(user_id=current_user.id).order_by(FarmerCrop.created_at.desc()).all()
    crop_choices = sorted(load_crop_catalog().keys())
    return render_template(
        "auth/profile.html",
        profile_form=profile_form,
        password_form=password_form,
        profile=user_profile,
        crops=crops,
        crop_choices=crop_choices,
    )


@auth_bp.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    user_profile = current_user.profile
    if user_profile is None:
        user_profile = UserProfile(user_id=current_user.id, full_name=current_user.email.split("@")[0])
        db.session.add(user_profile)
        db.session.commit()

    form = SettingsForm(obj=user_profile)
    if form.validate_on_submit():
        user_profile.preferred_units = form.preferred_units.data
        user_profile.notify_irrigation = bool(form.notify_irrigation.data)
        user_profile.notify_weather = bool(form.notify_weather.data)
        user_profile.notify_harvest = bool(form.notify_harvest.data)
        user_profile.notify_soil = bool(form.notify_soil.data)
        db.session.commit()
        flash("Settings saved successfully.", "success")
        return redirect(url_for("auth.settings"))

    weather_status = get_weather_provider_status()
    return render_template("auth/settings.html", form=form, weather_status=weather_status)
