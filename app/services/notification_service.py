"""Rule-based in-app notification service for Soil Whisperer.

All alerts are generated strictly from stored user records and actual weather
or model outputs. This module does NOT send or claim to send SMS/email unless
an external provider is explicitly integrated.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from app.extensions import db
from app.models import FarmerCrop, HarvestRecord, Notification, UserProfile, utcnow


def create_notification(
    user_id: int,
    category: str,
    severity: str,
    title: str,
    message: str,
    link_url: str | None = None,
    dedupe_hours: int = 12,
) -> Notification | None:
    """Create a notification unless an identical one exists within dedupe_hours."""
    cutoff = utcnow() - timedelta(hours=dedupe_hours)
    existing = Notification.query.filter(
        Notification.user_id == user_id,
        Notification.category == category,
        Notification.title == title,
        Notification.created_at >= cutoff,
    ).first()
    if existing:
        return existing

    note = Notification(
        user_id=user_id,
        category=category,
        severity=severity,
        title=title[:140],
        message=message,
        link_url=link_url,
    )
    db.session.add(note)
    db.session.commit()
    return note


def _get_profile(user_id: int) -> UserProfile | None:
    return UserProfile.query.filter_by(user_id=user_id).first()


def evaluate_weather_notifications(user_id: int, weather: dict[str, Any]) -> None:
    if not weather or not weather.get("available"):
        return
    profile = _get_profile(user_id)
    if profile and not profile.notify_weather:
        return

    rain = float(weather.get("rainfall") or 0.0)
    temp = float(weather.get("temperature") or 0.0)
    wind = float(weather.get("wind_speed") or 0.0)
    loc = weather.get("location", "your location")

    if rain >= 10.0:
        create_notification(
            user_id,
            "weather",
            "warning",
            "Significant Rainfall Detected",
            f"{rain:.1f} mm precipitation reported in {loc}. Consider delaying irrigation to prevent waterlogging.",
            "/agriculture/smart-irrigation",
        )
    if temp >= 36.0:
        create_notification(
            user_id,
            "weather",
            "alert",
            "High Heat Alert",
            f"Temperature in {loc} reached {temp:.1f}°C. Water sensitive crops early morning or dusk to curb heat stress.",
            "/agriculture/weather",
        )
    if wind >= 35.0:
        create_notification(
            user_id,
            "weather",
            "warning",
            "Strong Wind Advisory",
            f"Wind speed is {wind:.1f} km/h in {loc}. Avoid foliar spraying and inspect staked crops.",
            "/agriculture/weather",
        )


def evaluate_harvest_notifications(user_id: int) -> None:
    profile = _get_profile(user_id)
    if profile and not profile.notify_harvest:
        return

    today = date.today()
    horizon = today + timedelta(days=14)

    upcoming_crops = FarmerCrop.query.filter(
        FarmerCrop.user_id == user_id,
        FarmerCrop.status == "active",
        FarmerCrop.expected_harvest_date.isnot(None),
        FarmerCrop.expected_harvest_date <= horizon,
    ).all()
    for crop in upcoming_crops:
        days_left = (crop.expected_harvest_date - today).days
        if days_left <= 0:
            msg = f"{crop.crop_name} ({crop.field_name}) has reached its estimated harvest window. Inspect field maturity signs."
        else:
            msg = f"{crop.crop_name} ({crop.field_name}) is estimated to be ready in {days_left} day(s)."
        create_notification(
            user_id,
            "harvest",
            "info",
            f"Upcoming Harvest: {crop.crop_name}",
            msg,
            "/agriculture/harvest-prediction",
            dedupe_hours=24,
        )

    upcoming_records = HarvestRecord.query.filter(
        HarvestRecord.user_id == user_id,
        HarvestRecord.actual_harvest_date.is_(None),
        HarvestRecord.expected_harvest_date <= horizon,
    ).limit(3).all()
    for rec in upcoming_records:
        days_left = (rec.expected_harvest_date - today).days
        if days_left >= -7:
            create_notification(
                user_id,
                "harvest",
                "info",
                f"Harvest Reminder: {rec.crop_name}",
                f"Predicted midpoint harvest date for {rec.crop_name} is {rec.expected_harvest_date.strftime('%b %d, %Y')}.",
                "/agriculture/harvest-prediction",
                dedupe_hours=24,
            )


def evaluate_soil_notifications(user_id: int, analysis: dict[str, Any]) -> None:
    profile = _get_profile(user_id)
    if profile and not profile.notify_soil:
        return

    defs = analysis.get("deficiencies", [])
    if defs:
        create_notification(
            user_id,
            "soil",
            "warning" if analysis.get("health_score", 100) >= 50 else "alert",
            "Soil Nutrient / Condition Warning",
            f"Soil health score {analysis['health_score']}/100. Findings: {', '.join(defs[:3])}.",
            "/agriculture/fertilizer-guide",
            dedupe_hours=6,
        )


def evaluate_irrigation_notifications(user_id: int, crop_name: str, prediction: dict[str, Any]) -> None:
    profile = _get_profile(user_id)
    if profile and not profile.notify_irrigation:
        return

    if prediction.get("watering_required"):
        create_notification(
            user_id,
            "irrigation",
            "warning",
            f"Irrigation Recommended: {crop_name}",
            f"Estimated {prediction['recommended_water_mm']:.1f} mm needed. Best window: {prediction['suggested_time']}.",
            "/agriculture/smart-irrigation",
            dedupe_hours=6,
        )
