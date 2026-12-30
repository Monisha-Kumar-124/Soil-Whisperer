"""End-to-end route & persistence tests for all Soil Whisperer agriculture modules."""

from __future__ import annotations

from datetime import date, timedelta

from app.models import (
    CropRecommendationRecord,
    CropRotation,
    FarmerCrop,
    FertilizerRecord,
    HarvestRecord,
    IrrigationHistory,
    IrrigationPrediction,
    SoilAnalysis,
)


def test_crop_recommendation_saves_record(app, auth_client):
    resp = auth_client.post(
        "/agriculture/crop-recommendation",
        data={
            "nitrogen": "85", "phosphorus": "48", "potassium": "42",
            "ph": "6.1", "temperature": "26", "humidity": "84",
            "rainfall": "210", "soil_type": "Alluvial", "location": "Puducherry",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"Top Recommended Crops" in resp.data
    with app.app_context():
        assert CropRecommendationRecord.query.count() == 1


def test_soil_analysis_preserves_data_source(app, auth_client):
    resp = auth_client.post(
        "/agriculture/soil-analysis",
        data={
            "nitrogen": "30", "phosphorus": "22", "potassium": "28",
            "ph": "5.2", "moisture": "35", "temperature": "27",
            "organic_carbon": "0.35", "soil_type": "Red", "data_source": "demo_sample",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"Demonstration Sample" in resp.data
    assert b"Potential Deficiencies" in resp.data
    with app.app_context():
        s = SoilAnalysis.query.first()
        assert s is not None
        assert s.data_source == "demo_sample"
        assert s.organic_carbon == 0.35


def test_smart_irrigation_and_action_logging(app, auth_client):
    resp = auth_client.post(
        "/agriculture/smart-irrigation",
        data={
            "crop": "Tomato", "soil_moisture": "25", "expected_moisture": "62",
            "temperature": "32", "rainfall": "0", "humidity": "50",
            "days_since_last_irrigation": "5", "soil_type": "Loamy",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"Blaney-Criddle ETo" in resp.data

    with app.app_context():
        pred = IrrigationPrediction.query.first()
        assert pred is not None
        pred_id = pred.id

    log_resp = auth_client.post(
        "/agriculture/smart-irrigation/log",
        data={
            "prediction_id": str(pred_id),
            "crop_name": "Tomato",
            "action_taken": "irrigated",
            "water_applied_mm": "12.5",
            "duration_minutes": "40",
        },
        follow_redirects=True,
    )
    assert log_resp.status_code == 200
    with app.app_context():
        act = IrrigationHistory.query.first()
        assert act is not None
        assert act.water_applied_mm == 12.5


def test_fertilizer_guide_withholds_exact_dosage_without_lab_test(app, auth_client):
    resp = auth_client.post(
        "/agriculture/fertilizer-guide",
        data={
            "crop_name": "Maize", "growth_stage": "Vegetative / Development",
            "nitrogen": "30", "phosphorus": "25", "potassium": "15", "ph": "6.5",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"Exact fertilizer quantities are intentionally withheld" in resp.data
    assert b"Category Guidance Only" in resp.data
    with app.app_context():
        assert FertilizerRecord.query.first().has_lab_test is False


def test_crop_rotation_and_save_plan(app, auth_client):
    plan = auth_client.post(
        "/agriculture/crop-rotation",
        data={"action": "plan", "current_crop": "Maize", "soil_type": "Loamy", "season": "Rabi"},
        follow_redirects=True,
    )
    assert plan.status_code == 200
    assert b"3-Cycle Rotation Timeline" in plan.data

    save = auth_client.post(
        "/agriculture/crop-rotation",
        data={
            "action": "save_plan",
            "current_crop": "Maize",
            "soil_type": "Loamy",
            "season": "Rabi",
            "save_next_crop": "Soybean",
        },
        follow_redirects=True,
    )
    assert save.status_code == 200
    with app.app_context():
        r = CropRotation.query.first()
        assert r is not None and r.next_crop == "Soybean"


def test_harvest_prediction_uses_fao_stages(app, auth_client):
    sown = (date.today() - timedelta(days=40)).isoformat()
    resp = auth_client.post(
        "/agriculture/harvest-prediction",
        data={
            "crop_name": "Carrot",
            "sowing_date": sown,
            "variety": "Nantes",
            "location": "Ooty",
            "growing_conditions": "normal",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"FAO Crop Growth Timeline" in resp.data
    assert b"Estimated harvest window" in resp.data
    with app.app_context():
        h = HarvestRecord.query.first()
        assert h is not None and h.estimated_min_days == 100 and h.estimated_max_days == 150


def test_farmer_crop_crud(app, auth_client):
    auth_client.post(
        "/agriculture/crops/add",
        data={"crop_name": "Wheat", "field_name": "West Field", "area_acres": "2.5", "sowing_date": date.today().isoformat()},
        follow_redirects=True,
    )
    with app.app_context():
        c = FarmerCrop.query.first()
        assert c is not None and c.crop_name == "Wheat"
        cid = c.id

    auth_client.post(f"/agriculture/crops/{cid}/status", data={"status": "harvested"}, follow_redirects=True)
    with app.app_context():
        assert FarmerCrop.query.first().status == "harvested"

    auth_client.post(f"/agriculture/crops/{cid}/delete", follow_redirects=True)
    with app.app_context():
        assert FarmerCrop.query.count() == 0
