"""ML model loading, probability validity, validation, unknown crop handling, and Blaney-Criddle ETo tests."""

from __future__ import annotations

import pytest

from app.ml.crop_model import crop_recommender
from app.ml.irrigation_model import calculate_blaney_criddle_eto, irrigation_predictor


def test_blaney_criddle_matches_ieee_april_35n_benchmark():
    # IEEE Paper reports April at 35°N ≈ 5.6 mm/day
    eto = calculate_blaney_criddle_eto(temperature_c=24.3, month=4, latitude_deg=35.0)
    assert abs(eto - 5.6) <= 0.25


def test_crop_model_valid_predictions_and_probabilities():
    res = crop_recommender.predict_crops(
        nitrogen=90, phosphorus=45, potassium=45, ph=6.2,
        temperature=25, humidity=82, rainfall=220, soil_type="Clayey", top_k=3,
    )
    recs = res["recommendations"]
    assert len(recs) == 3
    total_prob = sum(r["probability"] for r in recs)
    assert 0.0 < total_prob <= 1.0001
    for r in recs:
        assert 0.0 <= r["probability"] <= 1.0
        assert len(r["reasons"]) >= 1
    assert res["model_metrics"]["accuracy"] > 0.0


def test_crop_model_rejects_invalid_numeric_ranges():
    with pytest.raises(ValueError):
        crop_recommender.predict_crops(
            nitrogen=-10, phosphorus=40, potassium=40, ph=6.5,
            temperature=25, humidity=70, rainfall=100,
        )
    with pytest.raises(ValueError):
        crop_recommender.predict_crops(
            nitrogen=50, phosphorus=40, potassium=40, ph=15.0,
            temperature=25, humidity=70, rainfall=100,
        )


def test_irrigation_model_dry_vs_wet_and_unknown_crop_warning():
    dry = irrigation_predictor.predict_irrigation(
        crop="Tomato", soil_moisture=22, expected_moisture=65,
        temperature=33, rainfall=0, humidity=45, days_since_last_irrigation=5, soil_type="Sandy Loam",
    )
    assert dry["watering_required"] is True
    assert dry["recommended_water_mm"] > 0
    assert dry["warning_message"] == ""

    wet = irrigation_predictor.predict_irrigation(
        crop="Rice", soil_moisture=88, expected_moisture=72,
        temperature=25, rainfall=25, humidity=88, days_since_last_irrigation=1, soil_type="Clayey",
    )
    assert wet["watering_required"] is False
    assert wet["recommended_water_mm"] == 0.0

    unknown = irrigation_predictor.predict_irrigation(
        crop="DragonFruitExotic", soil_moisture=30, expected_moisture=55,
        temperature=29, rainfall=0, humidity=55, days_since_last_irrigation=4, soil_type="Loamy",
    )
    assert "not present in the irrigation training dataset" in unknown["warning_message"]
    assert 0.0 <= unknown["confidence"] <= 1.0
