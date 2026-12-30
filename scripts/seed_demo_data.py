"""Optional seed script populating a clearly labeled demonstration farmer account.

Demo credentials (for local exploration and live preview):
    Email   : demo@soilwhisperer.com
    Password: DemoFarm123!

All seeded soil analyses are explicitly tagged data_source='demo_sample' so
they are never misrepresented as real sensor or laboratory measurements.
"""

from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.extensions import db  # noqa: E402
from app.models import (  # noqa: E402
    CropRecommendationRecord,
    CropRotation,
    FarmerCrop,
    FertilizerRecord,
    HarvestRecord,
    IrrigationHistory,
    IrrigationPrediction,
    Notification,
    SoilAnalysis,
    User,
    UserProfile,
    utcnow,
)
from app.services.recommendation_service import (  # noqa: E402
    predict_harvest,
    recommend_fertilizer,
)
from app.services.soil_service import analyze_soil  # noqa: E402


def seed_demo_records() -> None:
    """Seed the clearly labeled demo farmer inside an active Flask app context."""
    email = "demo@soilwhisperer.com"
    existing = User.query.filter_by(email=email).first()
    if existing:
        print(f"Demo user '{email}' already exists. Skipping duplicate seed.")
        return

    user = User(email=email)
    user.set_password("DemoFarm123!")
    db.session.add(user)
    db.session.flush()

    profile = UserProfile(
        user_id=user.id,
        full_name="Aarav Demo Farmer",
        phone="+91-90000-00000",
        location="Puducherry",
        state="Puducherry",
        district="Puducherry",
        farm_size_acres=4.5,
        primary_soil_type="Loamy",
    )
    db.session.add(profile)

    today = date.today()
    crops = [
        FarmerCrop(user_id=user.id, crop_name="Tomato", variety="Arka Rakshak", field_name="North Plot", area_acres=1.5, sowing_date=today - timedelta(days=90), expected_harvest_date=today + timedelta(days=48), status="active", notes="Drip irrigation enabled"),
        FarmerCrop(user_id=user.id, crop_name="Maize", variety="Hybrid Sweet", field_name="East Field", area_acres=2.0, sowing_date=today - timedelta(days=60), expected_harvest_date=today + timedelta(days=92), status="active", notes="Demo crop entry"),
        FarmerCrop(user_id=user.id, crop_name="Groundnut", variety="TMV-7", field_name="South Block", area_acres=1.0, sowing_date=today - timedelta(days=125), expected_harvest_date=today + timedelta(days=10), status="active", notes="Approaching maturity window"),
    ]
    db.session.add_all(crops)

    soil_inputs = [
        (21, 52, 34, 48, 6.2, 41, 28, 0.45),
        (12, 60, 38, 52, 6.4, 49, 27, 0.55),
        (4, 72, 44, 56, 6.6, 55, 26, 0.68),
    ]
    for days_ago, n, p, k, ph, moist, temp, oc in soil_inputs:
        res = analyze_soil(n, p, k, ph, moist, temp, "Loamy", organic_carbon=oc, data_source="demo_sample")
        db.session.add(SoilAnalysis(
            user_id=user.id,
            data_source="demo_sample",
            nitrogen=n, phosphorus=p, potassium=k, ph=ph,
            moisture=moist, temperature=temp, organic_carbon=oc,
            soil_type="Loamy",
            health_score=res["health_score"],
            health_status=res["health_status"],
            deficiencies_json=json.dumps(res["deficiencies"]),
            recommendations_json=json.dumps(res["recommendations"]),
            suitable_crops_json=json.dumps(res["suitable_crops"]),
            created_at=utcnow() - timedelta(days=days_ago),
        ))

    pred_samples = [
        (14, "Tomato", 34, 62, 31, 0.0, 56, 4, 6.27, True, 0.96, 14.5, "Early Morning (06:00 – 08:00)"),
        (10, "Tomato", 66, 62, 26, 18.0, 82, 1, 5.62, False, 0.94, 0.0, "No watering scheduled"),
        (6, "Maize", 39, 60, 30, 1.5, 58, 3, 6.14, True, 0.91, 11.2, "Early Morning (06:00 – 08:00)"),
        (2, "Groundnut", 48, 52, 28, 0.0, 62, 2, 5.88, False, 0.78, 0.0, "No watering scheduled"),
    ]
    for days_ago, cname, sm, em, temp, rain, hum, d_last, eto, req, conf, mm, win in pred_samples:
        pred = IrrigationPrediction(
            user_id=user.id,
            crop_name=cname,
            soil_moisture=sm,
            expected_moisture=em,
            temperature=temp,
            rainfall=rain,
            humidity=hum,
            days_since_last_irrigation=d_last,
            soil_type="Loamy",
            eto_mm_day=eto,
            watering_required=req,
            confidence=conf,
            recommended_water_mm=mm,
            suggested_time=win,
            reason="Demonstration record seeded for local dashboard exploration.",
            weather_source="demo_sample",
            warning_message="",
            created_at=utcnow() - timedelta(days=days_ago),
        )
        db.session.add(pred)
        db.session.flush()
        db.session.add(IrrigationHistory(
            user_id=user.id,
            prediction_id=pred.id,
            crop_name=cname,
            action_taken="irrigated" if req else "rain_covered" if rain > 10 else "skipped",
            water_applied_mm=mm if req else 0.0,
            duration_minutes=35 if req else 0,
            notes="Seeded demonstration action log",
            irrigated_at=utcnow() - timedelta(days=days_ago),
        ))

    fert = recommend_fertilizer("Tomato", 52, 34, 48, 6.2, "Mid-Season / Flowering", has_lab_test=False)
    db.session.add(FertilizerRecord(
        user_id=user.id,
        crop_name=fert["crop_name"],
        growth_stage=fert["growth_stage"],
        nitrogen=52, phosphorus=34, potassium=48, ph=6.2,
        has_lab_test=False,
        recommended_category=fert["recommended_category"][:200],
        nutrient_status_json=json.dumps(fert["nutrient_status"]),
        reason=fert["reason"],
        guidance=fert["guidance"],
        precautions=fert["precautions"],
    ))

    db.session.add(CropRotation(
        user_id=user.id,
        current_crop="Tomato",
        current_family="Solanaceae",
        next_crop="Green Bean",
        next_family="Fabaceae",
        season="Next Season",
        rotation_benefits="Legume breaks Solanaceae wilt/blight cycles and restores soil nitrogen.",
        notes="Planned demo rotation",
    ))

    hres = predict_harvest("Groundnut", today - timedelta(days=125), variety="TMV-7", location="Puducherry")
    db.session.add(HarvestRecord(
        user_id=user.id,
        crop_name=hres["crop_name"],
        variety=hres["variety"],
        location=hres["location"],
        sowing_date=hres["sowing_date"],
        estimated_min_days=hres["estimated_min_days"],
        estimated_max_days=hres["estimated_max_days"],
        expected_harvest_date=hres["expected_harvest_date"],
        current_stage=hres["current_stage"],
        days_remaining=hres["days_remaining"],
        growing_conditions=hres["growing_conditions"],
        readiness_guidance=hres["readiness_guidance"],
    ))

    db.session.add(CropRecommendationRecord(
        user_id=user.id,
        nitrogen=72, phosphorus=44, potassium=56, ph=6.6,
        temperature=26, humidity=68, rainfall=95,
        soil_type="Loamy", location="Puducherry",
        top_crop="Tomato", top_confidence=0.42,
        recommendations_json=json.dumps([{"crop": "Tomato", "confidence_pct": 42.0}]),
    ))

    db.session.add(Notification(
        user_id=user.id,
        category="harvest",
        severity="info",
        title="Demo Alert: Upcoming Harvest (Groundnut)",
        message="Seeded demo record for Groundnut is within 14 days of its estimated maturity window.",
        link_url="/agriculture/harvest-prediction",
    ))
    db.session.commit()
    print("Seeded demonstration farmer account successfully: demo@soilwhisperer.com / DemoFarm123!")


def seed_demo() -> None:
    from app import create_app

    app = create_app("development")
    with app.app_context():
        seed_demo_records()


if __name__ == "__main__":
    seed_demo()
