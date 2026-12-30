"""Landing page, main Farmer Dashboard, Chart.js JSON API, and notification routes."""

from __future__ import annotations

from collections import Counter
from datetime import date

from flask import jsonify, redirect, render_template, url_for
from flask_login import current_user, login_required

from app.dashboard import dashboard_bp
from app.extensions import db
from app.models import (
    CropRecommendationRecord,
    FarmerCrop,
    FertilizerRecord,
    HarvestRecord,
    IrrigationHistory,
    IrrigationPrediction,
    Notification,
    SoilAnalysis,
    WeatherHistory,
)
from app.services.notification_service import (
    evaluate_harvest_notifications,
    evaluate_weather_notifications,
)
from app.services.weather_service import get_weather_for_location


@dashboard_bp.route("/")
def landing():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))
    return render_template("landing.html")


@dashboard_bp.route("/dashboard")
@login_required
def index():
    profile = current_user.profile
    location_query = profile.weather_query_location if profile else ""
    weather = get_weather_for_location(location_query, user_id=current_user.id)

    evaluate_weather_notifications(current_user.id, weather)
    evaluate_harvest_notifications(current_user.id)

    active_crops = FarmerCrop.query.filter_by(user_id=current_user.id, status="active").all()
    latest_soil = (
        SoilAnalysis.query.filter_by(user_id=current_user.id)
        .order_by(SoilAnalysis.created_at.desc())
        .first()
    )
    latest_irrigation = (
        IrrigationPrediction.query.filter_by(user_id=current_user.id)
        .order_by(IrrigationPrediction.created_at.desc())
        .first()
    )
    latest_fertilizer = (
        FertilizerRecord.query.filter_by(user_id=current_user.id)
        .order_by(FertilizerRecord.created_at.desc())
        .first()
    )
    upcoming_harvest = (
        HarvestRecord.query.filter(
            HarvestRecord.user_id == current_user.id,
            HarvestRecord.actual_harvest_date.is_(None),
            HarvestRecord.expected_harvest_date >= date.today(),
        )
        .order_by(HarvestRecord.expected_harvest_date.asc())
        .first()
    )

    if not upcoming_harvest:
        upcoming_crop = (
            FarmerCrop.query.filter(
                FarmerCrop.user_id == current_user.id,
                FarmerCrop.status == "active",
                FarmerCrop.expected_harvest_date.isnot(None),
                FarmerCrop.expected_harvest_date >= date.today(),
            )
            .order_by(FarmerCrop.expected_harvest_date.asc())
            .first()
        )
    else:
        upcoming_crop = None

    harvest_days_remaining = None
    harvest_label = "No harvest planned"
    if upcoming_harvest:
        harvest_days_remaining = (upcoming_harvest.expected_harvest_date - date.today()).days
        harvest_label = f"{upcoming_harvest.crop_name} ({upcoming_harvest.expected_harvest_date.strftime('%b %d')})"
    elif upcoming_crop:
        harvest_days_remaining = (upcoming_crop.expected_harvest_date - date.today()).days
        harvest_label = f"{upcoming_crop.crop_name} ({upcoming_crop.expected_harvest_date.strftime('%b %d')})"

    notifications = (
        Notification.query.filter_by(user_id=current_user.id)
        .order_by(Notification.is_read.asc(), Notification.created_at.desc())
        .limit(6)
        .all()
    )

    recent_predictions = (
        IrrigationPrediction.query.filter_by(user_id=current_user.id)
        .order_by(IrrigationPrediction.created_at.desc())
        .limit(5)
        .all()
    )

    return render_template(
        "dashboard/index.html",
        profile=profile,
        today_str=date.today().strftime("%A, %B %d, %Y"),
        weather=weather,
        active_crops=active_crops,
        latest_soil=latest_soil,
        latest_irrigation=latest_irrigation,
        latest_fertilizer=latest_fertilizer,
        harvest_days_remaining=harvest_days_remaining,
        harvest_label=harvest_label,
        notifications=notifications,
        recent_predictions=recent_predictions,
    )


@dashboard_bp.route("/dashboard/api/charts")
@login_required
def charts_data():
    """Return real user-scoped datasets from SQLite for all 6 dashboard Chart.js charts."""
    uid = current_user.id

    # 1. Soil moisture levels (combine SoilAnalysis & IrrigationPrediction chronologically)
    moisture_points = []
    for s in SoilAnalysis.query.filter_by(user_id=uid).order_by(SoilAnalysis.created_at.desc()).limit(10).all():
        moisture_points.append((s.created_at, s.created_at.strftime("%b %d"), float(s.moisture), "Soil Test"))
    for p in IrrigationPrediction.query.filter_by(user_id=uid).order_by(IrrigationPrediction.created_at.desc()).limit(10).all():
        moisture_points.append((p.created_at, p.created_at.strftime("%b %d"), float(p.soil_moisture), "Irrigation Check"))
    moisture_points.sort(key=lambda x: x[0])
    moisture_points = moisture_points[-12:]

    # 2 & 3. Temperature trends & Rainfall statistics (from WeatherHistory, falling back to IrrigationPrediction records)
    wx_rows = WeatherHistory.query.filter_by(user_id=uid).order_by(WeatherHistory.fetched_at.asc()).limit(12).all()
    if wx_rows:
        temp_labels = [w.fetched_at.strftime("%b %d %H:%M") for w in wx_rows]
        temp_values = [round(float(w.temperature), 1) for w in wx_rows]
        rain_labels = [w.fetched_at.strftime("%b %d") for w in wx_rows]
        rain_values = [round(float(w.rainfall), 1) for w in wx_rows]
    else:
        irr_env = IrrigationPrediction.query.filter_by(user_id=uid).order_by(IrrigationPrediction.created_at.asc()).limit(12).all()
        temp_labels = [p.created_at.strftime("%b %d") for p in irr_env]
        temp_values = [round(float(p.temperature), 1) for p in irr_env]
        rain_labels = temp_labels[:]
        rain_values = [round(float(p.rainfall), 1) for p in irr_env]

    # 4. Crop distribution (FarmerCrop active/planned, else recent CropRecommendationRecord)
    crops = FarmerCrop.query.filter_by(user_id=uid).all()
    if crops:
        counts = Counter(c.crop_name for c in crops)
    else:
        recs = CropRecommendationRecord.query.filter_by(user_id=uid).all()
        counts = Counter(r.top_crop for r in recs)

    # 5. Irrigation history (predicted recommended depth vs actual logged depth)
    irr_preds = IrrigationPrediction.query.filter_by(user_id=uid).order_by(IrrigationPrediction.created_at.asc()).limit(10).all()
    irr_actions = IrrigationHistory.query.filter_by(user_id=uid).order_by(IrrigationHistory.irrigated_at.asc()).limit(10).all()
    if irr_actions:
        irr_labels = [a.irrigated_at.strftime("%b %d") for a in irr_actions]
        irr_applied = [round(float(a.water_applied_mm or 0.0), 1) for a in irr_actions]
        irr_series_label = "Water Applied (mm)"
    else:
        irr_labels = [p.created_at.strftime("%b %d") for p in irr_preds]
        irr_applied = [round(float(p.recommended_water_mm or 0.0), 1) for p in irr_preds]
        irr_series_label = "Predicted Need (mm)"

    # 6. Agricultural performance (Soil Health Score trend over time)
    soil_trend = SoilAnalysis.query.filter_by(user_id=uid).order_by(SoilAnalysis.created_at.asc()).limit(12).all()

    return jsonify({
        "soil_moisture": {
            "labels": [m[1] for m in moisture_points],
            "values": [m[2] for m in moisture_points],
        },
        "temperature": {
            "labels": temp_labels,
            "values": temp_values,
        },
        "rainfall": {
            "labels": rain_labels,
            "values": rain_values,
        },
        "crop_distribution": {
            "labels": list(counts.keys()),
            "values": list(counts.values()),
        },
        "irrigation_history": {
            "labels": irr_labels,
            "values": irr_applied,
            "series_label": irr_series_label,
        },
        "performance": {
            "labels": [s.created_at.strftime("%b %d") for s in soil_trend],
            "values": [round(float(s.health_score), 1) for s in soil_trend],
        },
    })


@dashboard_bp.route("/dashboard/notifications/<int:notification_id>/read", methods=["POST"])
@login_required
def mark_notification_read(notification_id: int):
    note = Notification.query.filter_by(id=notification_id, user_id=current_user.id).first_or_404()
    note.is_read = True
    db.session.commit()
    return jsonify({"ok": True, "id": notification_id})


@dashboard_bp.route("/dashboard/notifications/read-all", methods=["POST"])
@login_required
def mark_all_notifications_read():
    Notification.query.filter_by(user_id=current_user.id, is_read=False).update({"is_read": True})
    db.session.commit()
    return redirect(url_for("dashboard.index"))
