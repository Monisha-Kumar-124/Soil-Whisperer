"""Weather service caching/error handling, CSV/PDF reports, and dashboard chart API tests."""

from __future__ import annotations

from unittest.mock import patch

import requests

from app.services.weather_service import clear_weather_cache, get_weather_for_location


def test_weather_handles_api_failure_gracefully(app):
    clear_weather_cache()
    app.config["WEATHER_PROVIDER"] = "open-meteo"
    app.config["ENABLE_OPEN_METEO_FALLBACK"] = True
    with app.app_context():
        with patch("app.services.weather_service.requests.get", side_effect=requests.ConnectionError("Network down")):
            data = get_weather_for_location("Puducherry")
            assert data["available"] is False
            assert "unavailable" in data["error"].lower()


def test_weather_success_and_caching(app):
    clear_weather_cache()
    app.config["WEATHER_PROVIDER"] = "open-meteo"
    app.config["ENABLE_OPEN_METEO_FALLBACK"] = True

    mock_payload = {
        "available": True,
        "location": "Puducherry, India",
        "temperature": 29.4,
        "humidity": 71.0,
        "rainfall": 0.0,
        "wind_speed": 11.2,
        "condition": "Partly Cloudy",
        "icon": "fa-cloud-sun",
        "forecast": [],
        "source": "Open-Meteo",
        "fetched_at": "2026-12-30 12:00 UTC",
        "cached": False,
        "error": "",
    }
    with app.app_context():
        with patch("app.services.weather_service._fetch_open_meteo", return_value=mock_payload) as mock_fn:
            first = get_weather_for_location("Puducherry")
            second = get_weather_for_location("Puducherry")
            assert first["available"] is True and first["cached"] is False
            assert second["available"] is True and second["cached"] is True
            assert mock_fn.call_count == 1


def test_csv_and_pdf_reports_export(auth_client):
    auth_client.post(
        "/agriculture/soil-analysis",
        data={"nitrogen": "70", "phosphorus": "45", "potassium": "55", "ph": "6.5", "moisture": "54", "temperature": "25", "soil_type": "Loamy", "data_source": "manual_lab_test"},
    )
    for rtype in ["all", "crops", "soil", "irrigation", "fertilizer", "harvest"]:
        csv_resp = auth_client.get(f"/agriculture/reports/export/csv/{rtype}")
        assert csv_resp.status_code == 200
        assert "text/csv" in csv_resp.content_type
        assert len(csv_resp.data) > 20

    pdf_resp = auth_client.get("/agriculture/reports/export/pdf")
    assert pdf_resp.status_code == 200
    assert pdf_resp.content_type == "application/pdf"
    assert pdf_resp.data.startswith(b"%PDF")


def test_dashboard_charts_api_returns_real_records(auth_client):
    auth_client.post(
        "/agriculture/soil-analysis",
        data={"nitrogen": "75", "phosphorus": "42", "potassium": "50", "ph": "6.7", "moisture": "58", "temperature": "26", "soil_type": "Loamy", "data_source": "iot_sensor"},
    )
    auth_client.post("/agriculture/crops/add", data={"crop_name": "Tomato", "field_name": "North"})

    resp = auth_client.get("/dashboard/api/charts")
    assert resp.status_code == 200
    data = resp.get_json()
    assert 58.0 in data["soil_moisture"]["values"]
    assert "Tomato" in data["crop_distribution"]["labels"]
    assert len(data["performance"]["values"]) == 1
