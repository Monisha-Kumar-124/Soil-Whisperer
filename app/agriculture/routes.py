"""Routes for all Soil Whisperer agricultural intelligence modules."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta

from flask import Response, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.agriculture import agriculture_bp
from app.extensions import db
from app.ml.crop_model import crop_recommender
from app.ml.irrigation_model import irrigation_predictor
from app.models import (
    CropRecommendationRecord,
    CropRotation,
    FarmerCrop,
    FertilizerRecord,
    HarvestRecord,
    IrrigationHistory,
    IrrigationPrediction,
    SoilAnalysis,
    WeatherHistory,
    utcnow,
)
from app.services.notification_service import (
    evaluate_irrigation_notifications,
    evaluate_soil_notifications,
    evaluate_weather_notifications,
)
from app.services.recommendation_service import (
    plan_crop_rotation,
    predict_harvest,
    recommend_fertilizer,
)
from app.services.report_service import generate_csv_report, generate_pdf_report
from app.services.soil_service import analyze_soil, load_crop_catalog
from app.services.weather_service import get_weather_for_location

SOIL_TYPES = ["Loamy", "Sandy Loam", "Clayey", "Clay Loam", "Alluvial", "Black", "Red"]
GROWTH_STAGES = ["Initial / Sowing", "Vegetative / Development", "Mid-Season / Flowering", "Late Season / Maturity"]


def _parse_float(raw: str | None, label: str, required: bool = True) -> float | None:
    if raw is None or raw.strip() == "":
        if required:
            raise ValueError(f"{label} is required.")
        return None
    try:
        return float(raw.strip())
    except ValueError as exc:
        raise ValueError(f"{label} must be a valid number.") from exc


def _parse_int(raw: str | None, label: str, required: bool = True) -> int | None:
    if raw is None or raw.strip() == "":
        if required:
            raise ValueError(f"{label} is required.")
        return None
    try:
        return int(float(raw.strip()))
    except ValueError as exc:
        raise ValueError(f"{label} must be a whole number.") from exc


def _parse_date(raw: str | None, label: str, required: bool = True) -> date | None:
    if raw is None or raw.strip() == "":
        if required:
            raise ValueError(f"{label} is required.")
        return None
    try:
        return datetime.strptime(raw.strip(), "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValueError(f"{label} must use YYYY-MM-DD format.") from exc


@agriculture_bp.route("/crop-recommendation", methods=["GET", "POST"])
@login_required
def crop_recommendation():
    result = None
    profile = current_user.profile
    form_values = {
        "nitrogen": "80",
        "phosphorus": "45",
        "potassium": "45",
        "ph": "6.5",
        "temperature": "25",
        "humidity": "70",
        "rainfall": "95",
        "soil_type": profile.primary_soil_type if profile else "Loamy",
        "location": profile.display_location if profile else "",
    }

    if request.method == "POST":
        for k in form_values:
            form_values[k] = request.form.get(k, form_values[k]).strip()
        try:
            n = _parse_float(form_values["nitrogen"], "Nitrogen (N)")
            p = _parse_float(form_values["phosphorus"], "Phosphorus (P)")
            k = _parse_float(form_values["potassium"], "Potassium (K)")
            ph = _parse_float(form_values["ph"], "Soil pH")
            temp = _parse_float(form_values["temperature"], "Temperature (°C)")
            hum = _parse_float(form_values["humidity"], "Humidity (%)")
            rain = _parse_float(form_values["rainfall"], "Rainfall (mm)")
            soil_type = form_values["soil_type"] or "Loamy"
            location = form_values["location"]

            result = crop_recommender.predict_crops(
                nitrogen=n,
                phosphorus=p,
                potassium=k,
                ph=ph,
                temperature=temp,
                humidity=hum,
                rainfall=rain,
                soil_type=soil_type,
                top_k=3,
            )

            rec = CropRecommendationRecord(
                user_id=current_user.id,
                nitrogen=n,
                phosphorus=p,
                potassium=k,
                ph=ph,
                temperature=temp,
                humidity=hum,
                rainfall=rain,
                soil_type=soil_type,
                location=location,
                top_crop=result["top_crop"],
                top_confidence=result["top_confidence"],
                recommendations_json=json.dumps(result["recommendations"]),
            )
            db.session.add(rec)
            db.session.commit()
            flash(f"Top ML crop recommendation: {result['top_crop']}.", "success")
        except (ValueError, RuntimeError) as exc:
            flash(str(exc), "danger")

    history = (
        CropRecommendationRecord.query.filter_by(user_id=current_user.id)
        .order_by(CropRecommendationRecord.created_at.desc())
        .limit(8)
        .all()
    )
    return render_template(
        "agriculture/crop_recommendation.html",
        result=result,
        form_values=form_values,
        soil_types=SOIL_TYPES,
        history=history,
        model_metrics=crop_recommender.get_metrics(),
    )


@agriculture_bp.route("/crops/add", methods=["POST"])
@login_required
def add_farmer_crop():
    crop_name = (request.form.get("crop_name") or "").strip()
    if not crop_name:
        flash("Crop name is required.", "danger")
        return redirect(request.referrer or url_for("agriculture.history"))

    variety = (request.form.get("variety") or "").strip()[:100]
    field_name = (request.form.get("field_name") or "Main Field").strip()[:100]
    status = request.form.get("status", "active").strip()
    if status not in {"active", "harvested", "planned"}:
        status = "active"
    notes = (request.form.get("notes") or "").strip()

    try:
        area = _parse_float(request.form.get("area_acres"), "Area (acres)", required=False)
        sowing = _parse_date(request.form.get("sowing_date"), "Sowing date", required=False)
        harvest = _parse_date(request.form.get("expected_harvest_date"), "Expected harvest date", required=False)
        if sowing and not harvest:
            info = load_crop_catalog().get(crop_name)
            if info and "maturity_days" in info:
                mid = (info["maturity_days"]["min_total"] + info["maturity_days"]["max_total"]) // 2
                harvest = sowing + timedelta(days=mid)
    except ValueError as exc:
        flash(str(exc), "danger")
        return redirect(request.referrer or url_for("agriculture.history"))

    crop = FarmerCrop(
        user_id=current_user.id,
        crop_name=crop_name[:80],
        variety=variety,
        field_name=field_name,
        area_acres=area,
        sowing_date=sowing,
        expected_harvest_date=harvest,
        status=status,
        notes=notes,
    )
    db.session.add(crop)
    db.session.commit()
    flash(f"Added {crop.crop_name} to My Crops.", "success")
    return redirect(request.referrer or url_for("agriculture.history"))


@agriculture_bp.route("/crops/<int:crop_id>/status", methods=["POST"])
@login_required
def update_crop_status(crop_id: int):
    crop = FarmerCrop.query.filter_by(id=crop_id, user_id=current_user.id).first_or_404()
    new_status = request.form.get("status", "harvested")
    if new_status in {"active", "harvested", "planned"}:
        crop.status = new_status
        db.session.commit()
        flash(f"Updated {crop.crop_name} status to {new_status.title()}.", "success")
    return redirect(request.referrer or url_for("agriculture.history"))


@agriculture_bp.route("/crops/<int:crop_id>/delete", methods=["POST"])
@login_required
def delete_farmer_crop(crop_id: int):
    crop = FarmerCrop.query.filter_by(id=crop_id, user_id=current_user.id).first_or_404()
    name = crop.crop_name
    db.session.delete(crop)
    db.session.commit()
    flash(f"Removed {name} from My Crops.", "info")
    return redirect(request.referrer or url_for("agriculture.history"))


@agriculture_bp.route("/soil-analysis", methods=["GET", "POST"])
@login_required
def soil_analysis():
    result = None
    profile = current_user.profile
    form_values = {
        "nitrogen": "65",
        "phosphorus": "40",
        "potassium": "50",
        "ph": "6.6",
        "moisture": "52",
        "temperature": "26",
        "organic_carbon": "",
        "soil_type": profile.primary_soil_type if profile else "Loamy",
        "data_source": "manual_lab_test",
    }

    if request.method == "POST":
        for k in form_values:
            form_values[k] = request.form.get(k, form_values[k]).strip()
        try:
            n = _parse_float(form_values["nitrogen"], "Nitrogen (N)")
            p = _parse_float(form_values["phosphorus"], "Phosphorus (P)")
            k = _parse_float(form_values["potassium"], "Potassium (K)")
            ph = _parse_float(form_values["ph"], "Soil pH")
            moisture = _parse_float(form_values["moisture"], "Soil Moisture (%)")
            temp = _parse_float(form_values["temperature"], "Soil Temperature (°C)")
            oc = _parse_float(form_values["organic_carbon"], "Organic Carbon (%)", required=False)
            soil_type = form_values["soil_type"] or "Loamy"
            data_source = form_values["data_source"] or "manual_lab_test"

            result = analyze_soil(
                nitrogen=n,
                phosphorus=p,
                potassium=k,
                ph=ph,
                moisture=moisture,
                temperature=temp,
                soil_type=soil_type,
                organic_carbon=oc,
                data_source=data_source,
            )

            record = SoilAnalysis(
                user_id=current_user.id,
                data_source=result["data_source"],
                nitrogen=n,
                phosphorus=p,
                potassium=k,
                ph=ph,
                moisture=moisture,
                temperature=temp,
                organic_carbon=oc,
                soil_type=soil_type,
                health_score=result["health_score"],
                health_status=result["health_status"],
                deficiencies_json=json.dumps(result["deficiencies"]),
                recommendations_json=json.dumps(result["recommendations"]),
                suitable_crops_json=json.dumps(result["suitable_crops"]),
            )
            db.session.add(record)
            db.session.commit()
            evaluate_soil_notifications(current_user.id, result)
            flash(f"Soil analysis saved. Health score: {result['health_score']}/100 ({result['health_status']}).", "success")
        except ValueError as exc:
            flash(str(exc), "danger")

    history = (
        SoilAnalysis.query.filter_by(user_id=current_user.id)
        .order_by(SoilAnalysis.created_at.desc())
        .limit(8)
        .all()
    )
    return render_template(
        "agriculture/soil_analysis.html",
        result=result,
        form_values=form_values,
        soil_types=SOIL_TYPES,
        history=history,
    )


@agriculture_bp.route("/smart-irrigation", methods=["GET", "POST"])
@login_required
def smart_irrigation():
    result = None
    saved_prediction_id = None
    profile = current_user.profile
    catalog_crops = sorted(load_crop_catalog().keys())
    known_crops = irrigation_predictor.known_crops() or catalog_crops
    crop_options = sorted(set(catalog_crops) | set(known_crops))

    form_values = {
        "crop": "Tomato",
        "custom_crop": "",
        "soil_moisture": "38",
        "expected_moisture": "60",
        "temperature": "29",
        "rainfall": "0",
        "humidity": "60",
        "days_since_last_irrigation": "3",
        "soil_type": profile.primary_soil_type if profile else "Loamy",
        "weather_source": "manual_entry",
    }

    if request.method == "POST":
        for k in form_values:
            form_values[k] = request.form.get(k, form_values[k]).strip()
        try:
            crop_name = form_values["custom_crop"] or form_values["crop"]
            moisture = _parse_float(form_values["soil_moisture"], "Soil Moisture (%)")
            expected = _parse_float(form_values["expected_moisture"], "Expected Moisture (%)")
            temp = _parse_float(form_values["temperature"], "Temperature (°C)")
            rain = _parse_float(form_values["rainfall"], "Rainfall (mm)")
            hum = _parse_float(form_values["humidity"], "Humidity (%)")
            days_since = _parse_int(form_values["days_since_last_irrigation"], "Days Since Last Irrigation")
            soil_type = form_values["soil_type"] or "Loamy"
            weather_source = form_values["weather_source"] or "manual_entry"

            result = irrigation_predictor.predict_irrigation(
                crop=crop_name,
                soil_moisture=moisture,
                expected_moisture=expected,
                temperature=temp,
                rainfall=rain,
                humidity=hum,
                days_since_last_irrigation=days_since,
                soil_type=soil_type,
            )

            pred = IrrigationPrediction(
                user_id=current_user.id,
                crop_name=crop_name[:80],
                soil_moisture=moisture,
                expected_moisture=expected,
                temperature=temp,
                rainfall=rain,
                humidity=hum,
                days_since_last_irrigation=days_since,
                soil_type=soil_type,
                eto_mm_day=result["eto_mm_day"],
                watering_required=result["watering_required"],
                confidence=result["confidence"],
                recommended_water_mm=result["recommended_water_mm"],
                suggested_time=result["suggested_time"],
                reason=result["reason"],
                weather_source=weather_source[:80],
                warning_message=result["warning_message"],
            )
            db.session.add(pred)
            db.session.commit()
            saved_prediction_id = pred.id
            evaluate_irrigation_notifications(current_user.id, crop_name, result)
            flash(
                "Irrigation recommended." if result["watering_required"] else "No irrigation needed right now.",
                "warning" if result["watering_required"] else "success",
            )
        except (ValueError, RuntimeError) as exc:
            flash(str(exc), "danger")

    predictions = (
        IrrigationPrediction.query.filter_by(user_id=current_user.id)
        .order_by(IrrigationPrediction.created_at.desc())
        .limit(10)
        .all()
    )
    actions = (
        IrrigationHistory.query.filter_by(user_id=current_user.id)
        .order_by(IrrigationHistory.irrigated_at.desc())
        .limit(10)
        .all()
    )
    return render_template(
        "agriculture/smart_irrigation.html",
        result=result,
        saved_prediction_id=saved_prediction_id,
        form_values=form_values,
        crop_options=crop_options,
        soil_types=SOIL_TYPES,
        predictions=predictions,
        actions=actions,
        model_metrics=irrigation_predictor.get_metrics(),
    )


@agriculture_bp.route("/smart-irrigation/log", methods=["POST"])
@login_required
def log_irrigation_action():
    crop_name = (request.form.get("crop_name") or "").strip()
    action_taken = (request.form.get("action_taken") or "irrigated").strip()
    if not crop_name:
        flash("Crop name is required to log an irrigation action.", "danger")
        return redirect(url_for("agriculture.smart_irrigation"))
    if action_taken not in {"irrigated", "skipped", "delayed", "rain_covered"}:
        action_taken = "irrigated"

    try:
        pred_id = _parse_int(request.form.get("prediction_id"), "Prediction ID", required=False)
        if pred_id is not None:
            owned = IrrigationPrediction.query.filter_by(id=pred_id, user_id=current_user.id).first()
            if not owned:
                pred_id = None
        water_mm = _parse_float(request.form.get("water_applied_mm"), "Water applied (mm)", required=False) or 0.0
        duration = _parse_int(request.form.get("duration_minutes"), "Duration (minutes)", required=False) or 0
    except ValueError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("agriculture.smart_irrigation"))

    entry = IrrigationHistory(
        user_id=current_user.id,
        prediction_id=pred_id,
        crop_name=crop_name[:80],
        action_taken=action_taken,
        water_applied_mm=max(0.0, water_mm),
        duration_minutes=max(0, duration),
        notes=(request.form.get("notes") or "").strip(),
        irrigated_at=utcnow(),
    )
    db.session.add(entry)
    db.session.commit()
    flash(f"Logged irrigation action ({action_taken}) for {crop_name}.", "success")
    return redirect(url_for("agriculture.smart_irrigation"))


@agriculture_bp.route("/weather/api/current")
@login_required
def api_current_weather():
    profile = current_user.profile
    location = (request.args.get("location") or (profile.weather_query_location if profile else "")).strip()
    return jsonify(get_weather_for_location(location, user_id=None))


@agriculture_bp.route("/fertilizer-guide", methods=["GET", "POST"])
@login_required
def fertilizer_guide():
    result = None
    crop_options = sorted(load_crop_catalog().keys())
    form_values = {
        "crop_name": "Tomato",
        "growth_stage": "Vegetative / Development",
        "nitrogen": "55",
        "phosphorus": "32",
        "potassium": "40",
        "ph": "6.3",
        "has_lab_test": False,
    }

    if request.method == "POST":
        form_values["crop_name"] = request.form.get("crop_name", "Tomato").strip()
        form_values["growth_stage"] = request.form.get("growth_stage", "Vegetative / Development").strip()
        form_values["nitrogen"] = request.form.get("nitrogen", "").strip()
        form_values["phosphorus"] = request.form.get("phosphorus", "").strip()
        form_values["potassium"] = request.form.get("potassium", "").strip()
        form_values["ph"] = request.form.get("ph", "").strip()
        form_values["has_lab_test"] = request.form.get("has_lab_test") in ("on", "true", "1", "yes")
        try:
            n = _parse_float(form_values["nitrogen"], "Nitrogen (N)")
            p = _parse_float(form_values["phosphorus"], "Phosphorus (P)")
            k = _parse_float(form_values["potassium"], "Potassium (K)")
            ph = _parse_float(form_values["ph"], "Soil pH")
            if not (0 <= n <= 300 and 0 <= p <= 200 and 0 <= k <= 300 and 3.0 <= ph <= 10.0):
                raise ValueError("Ensure N/K are 0–300, P is 0–200, and pH is 3.0–10.0.")

            result = recommend_fertilizer(
                crop_name=form_values["crop_name"],
                nitrogen=n,
                phosphorus=p,
                potassium=k,
                ph=ph,
                growth_stage=form_values["growth_stage"],
                has_lab_test=form_values["has_lab_test"],
            )

            rec = FertilizerRecord(
                user_id=current_user.id,
                crop_name=result["crop_name"],
                growth_stage=result["growth_stage"],
                nitrogen=n,
                phosphorus=p,
                potassium=k,
                ph=ph,
                has_lab_test=result["has_lab_test"],
                recommended_category=result["recommended_category"][:200],
                nutrient_status_json=json.dumps(result["nutrient_status"]),
                reason=result["reason"],
                guidance=result["guidance"],
                precautions=result["precautions"],
            )
            db.session.add(rec)
            db.session.commit()
            flash("Fertilizer guidance generated and saved.", "success")
        except ValueError as exc:
            flash(str(exc), "danger")

    history = (
        FertilizerRecord.query.filter_by(user_id=current_user.id)
        .order_by(FertilizerRecord.created_at.desc())
        .limit(8)
        .all()
    )
    return render_template(
        "agriculture/fertilizer_guide.html",
        result=result,
        form_values=form_values,
        crop_options=crop_options,
        growth_stages=GROWTH_STAGES,
        history=history,
    )


@agriculture_bp.route("/crop-rotation", methods=["GET", "POST"])
@login_required
def crop_rotation():
    result = None
    profile = current_user.profile
    crop_options = sorted(load_crop_catalog().keys())
    form_values = {
        "current_crop": "Maize",
        "soil_type": profile.primary_soil_type if profile else "Loamy",
        "season": "Next Season (Rabi/Post-Monsoon)",
        "save_next_crop": "",
        "notes": "",
    }

    if request.method == "POST":
        action = request.form.get("action", "plan")
        for k in form_values:
            form_values[k] = request.form.get(k, form_values[k]).strip()

        if action == "save_plan":
            next_crop = form_values["save_next_crop"]
            cur_crop = form_values["current_crop"]
            plan = plan_crop_rotation(cur_crop, soil_type=form_values["soil_type"], season=form_values["season"])
            catalog = load_crop_catalog()
            matched = next((s for s in plan["suggestions"] if s["crop"] == next_crop), None)
            benefit = matched["reason"] if matched else "Diversifies botanical family and balances soil nutrients."
            rotation = CropRotation(
                user_id=current_user.id,
                current_crop=cur_crop[:80],
                current_family=catalog.get(cur_crop, {}).get("family", "—"),
                next_crop=next_crop[:80],
                next_family=catalog.get(next_crop, {}).get("family", "—"),
                season=form_values["season"][:40],
                rotation_benefits=benefit,
                notes=form_values["notes"],
            )
            db.session.add(rotation)
            db.session.commit()
            flash(f"Saved rotation plan: {cur_crop} → {next_crop}.", "success")
            result = plan
        else:
            result = plan_crop_rotation(
                form_values["current_crop"],
                soil_type=form_values["soil_type"],
                season=form_values["season"],
            )

    saved_rotations = (
        CropRotation.query.filter_by(user_id=current_user.id)
        .order_by(CropRotation.created_at.desc())
        .limit(10)
        .all()
    )
    return render_template(
        "agriculture/crop_rotation.html",
        result=result,
        form_values=form_values,
        crop_options=crop_options,
        soil_types=SOIL_TYPES,
        saved_rotations=saved_rotations,
    )


@agriculture_bp.route("/harvest-prediction", methods=["GET", "POST"])
@login_required
def harvest_prediction():
    result = None
    profile = current_user.profile
    crop_options = sorted(load_crop_catalog().keys())
    form_values = {
        "crop_name": "Tomato",
        "sowing_date": (date.today() - timedelta(days=45)).isoformat(),
        "variety": "",
        "location": profile.display_location if profile else "",
        "growing_conditions": "normal",
    }

    if request.method == "POST":
        for k in form_values:
            form_values[k] = request.form.get(k, form_values[k]).strip()
        try:
            sowing = _parse_date(form_values["sowing_date"], "Sowing date")
            result = predict_harvest(
                crop_name=form_values["crop_name"],
                sowing_date=sowing,
                variety=form_values["variety"],
                location=form_values["location"],
                growing_conditions=form_values["growing_conditions"],
            )
            rec = HarvestRecord(
                user_id=current_user.id,
                crop_name=result["crop_name"][:80],
                variety=result["variety"][:100],
                location=result["location"][:160],
                sowing_date=result["sowing_date"],
                estimated_min_days=result["estimated_min_days"],
                estimated_max_days=result["estimated_max_days"],
                expected_harvest_date=result["expected_harvest_date"],
                current_stage=result["current_stage"][:60],
                days_remaining=result["days_remaining"],
                growing_conditions=result["growing_conditions"][:40],
                readiness_guidance=result["readiness_guidance"],
            )
            db.session.add(rec)
            db.session.commit()
            flash(
                f"Estimated harvest window for {result['crop_name']}: "
                f"{result['earliest_harvest_date'].strftime('%b %d, %Y')} – {result['latest_harvest_date'].strftime('%b %d, %Y')}.",
                "success",
            )
        except ValueError as exc:
            flash(str(exc), "danger")

    history = (
        HarvestRecord.query.filter_by(user_id=current_user.id)
        .order_by(HarvestRecord.created_at.desc())
        .limit(10)
        .all()
    )
    return render_template(
        "agriculture/harvest_prediction.html",
        result=result,
        form_values=form_values,
        crop_options=crop_options,
        history=history,
    )


@agriculture_bp.route("/weather", methods=["GET", "POST"])
@login_required
def weather():
    profile = current_user.profile
    default_loc = profile.weather_query_location if profile else ""
    query_loc = default_loc
    force_refresh = False

    if request.method == "POST":
        query_loc = (request.form.get("location") or default_loc).strip()
        force_refresh = request.form.get("force_refresh") == "1"

    weather_data = get_weather_for_location(query_loc, user_id=current_user.id, force_refresh=force_refresh)
    evaluate_weather_notifications(current_user.id, weather_data)

    irrigation_note = ""
    if weather_data.get("available"):
        rain = float(weather_data.get("rainfall") or 0.0)
        temp = float(weather_data.get("temperature") or 0.0)
        fc_rain = sum(float(d.get("rainfall") or 0.0) for d in weather_data.get("forecast", [])[:2])
        if rain >= 10.0 or fc_rain >= 15.0:
            irrigation_note = "Significant rainfall is occurring or forecast in the next 48 hours. Consider postponing scheduled irrigation and checking field drainage."
        elif temp >= 34.0:
            irrigation_note = "High temperatures increase Blaney-Criddle evapotranspiration (ETo). Prefer early morning or dusk irrigation to limit evaporation."
        else:
            irrigation_note = "Weather conditions appear moderate. Combine current readings with your soil moisture level in Smart Irrigation for an accurate decision."

    wx_history = (
        WeatherHistory.query.filter_by(user_id=current_user.id)
        .order_by(WeatherHistory.fetched_at.desc())
        .limit(10)
        .all()
    )
    return render_template(
        "agriculture/weather.html",
        weather=weather_data,
        query_loc=query_loc,
        irrigation_note=irrigation_note,
        wx_history=wx_history,
    )


@agriculture_bp.route("/history")
@login_required
def history():
    uid = current_user.id
    now = utcnow()
    week_ago = now - timedelta(days=7)
    month_ago = now - timedelta(days=30)

    stats = {
        "weekly_irrigation_checks": IrrigationPrediction.query.filter(IrrigationPrediction.user_id == uid, IrrigationPrediction.created_at >= week_ago).count(),
        "monthly_irrigation_checks": IrrigationPrediction.query.filter(IrrigationPrediction.user_id == uid, IrrigationPrediction.created_at >= month_ago).count(),
        "weekly_soil_tests": SoilAnalysis.query.filter(SoilAnalysis.user_id == uid, SoilAnalysis.created_at >= week_ago).count(),
        "monthly_soil_tests": SoilAnalysis.query.filter(SoilAnalysis.user_id == uid, SoilAnalysis.created_at >= month_ago).count(),
        "total_crops": FarmerCrop.query.filter_by(user_id=uid).count(),
        "total_water_logged_mm": round(
            sum(float(a.water_applied_mm or 0.0) for a in IrrigationHistory.query.filter(IrrigationHistory.user_id == uid, IrrigationHistory.irrigated_at >= month_ago).all()),
            1,
        ),
    }

    return render_template(
        "agriculture/history.html",
        stats=stats,
        crops=FarmerCrop.query.filter_by(user_id=uid).order_by(FarmerCrop.created_at.desc()).all(),
        soils=SoilAnalysis.query.filter_by(user_id=uid).order_by(SoilAnalysis.created_at.desc()).limit(25).all(),
        predictions=IrrigationPrediction.query.filter_by(user_id=uid).order_by(IrrigationPrediction.created_at.desc()).limit(25).all(),
        irrigation_actions=IrrigationHistory.query.filter_by(user_id=uid).order_by(IrrigationHistory.irrigated_at.desc()).limit(25).all(),
        fertilizers=FertilizerRecord.query.filter_by(user_id=uid).order_by(FertilizerRecord.created_at.desc()).limit(25).all(),
        rotations=CropRotation.query.filter_by(user_id=uid).order_by(CropRotation.created_at.desc()).limit(25).all(),
        harvests=HarvestRecord.query.filter_by(user_id=uid).order_by(HarvestRecord.created_at.desc()).limit(25).all(),
        crop_recs=CropRecommendationRecord.query.filter_by(user_id=uid).order_by(CropRecommendationRecord.created_at.desc()).limit(25).all(),
        crop_choices=sorted(load_crop_catalog().keys()),
    )


@agriculture_bp.route("/reports")
@login_required
def reports():
    uid = current_user.id
    counts = {
        "crops": FarmerCrop.query.filter_by(user_id=uid).count(),
        "soil": SoilAnalysis.query.filter_by(user_id=uid).count(),
        "irrigation": IrrigationPrediction.query.filter_by(user_id=uid).count(),
        "fertilizer": FertilizerRecord.query.filter_by(user_id=uid).count(),
        "harvest": HarvestRecord.query.filter_by(user_id=uid).count(),
        "recommendations": CropRecommendationRecord.query.filter_by(user_id=uid).count(),
    }
    return render_template("agriculture/reports.html", counts=counts)


@agriculture_bp.route("/reports/export/csv/<string:report_type>")
@login_required
def export_csv(report_type: str):
    allowed = {"all", "crops", "soil", "irrigation", "fertilizer", "harvest"}
    rtype = report_type.lower().strip()
    if rtype not in allowed:
        flash("Unsupported report type requested.", "danger")
        return redirect(url_for("agriculture.reports"))

    filename, csv_text = generate_csv_report(current_user.id, rtype)
    return Response(
        csv_text,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@agriculture_bp.route("/reports/export/pdf")
@login_required
def export_pdf():
    filename, pdf_bytes = generate_pdf_report(current_user, current_user.profile)
    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
