"""Soil health evaluation service grounded in ICAR/FAO threshold ranges."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

CATALOG_PATH = Path(__file__).resolve().parent.parent.parent / "datasets" / "crop_catalog.json"


def load_crop_catalog() -> dict[str, Any]:
    if not CATALOG_PATH.exists():
        return {}
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


def _score_band(value: float, low_opt: float, high_opt: float, margin: float) -> tuple[float, str]:
    if low_opt <= value <= high_opt:
        return 100.0, "Optimal"
    if value < low_opt:
        diff = low_opt - value
        score = max(15.0, 100.0 - (diff / max(margin, 0.1)) * 70.0)
        return round(score, 1), "Low"
    diff = value - high_opt
    score = max(20.0, 100.0 - (diff / max(margin, 0.1)) * 65.0)
    return round(score, 1), "High"


def analyze_soil(
    nitrogen: float,
    phosphorus: float,
    potassium: float,
    ph: float,
    moisture: float,
    temperature: float,
    soil_type: str = "Loamy",
    organic_carbon: float | None = None,
    data_source: str = "manual_lab_test",
) -> dict[str, Any]:
    """Evaluate soil parameters, deficiencies, improvement advice, and crop matches."""
    if not (0 <= nitrogen <= 300):
        raise ValueError("Nitrogen must be between 0 and 300.")
    if not (0 <= phosphorus <= 200):
        raise ValueError("Phosphorus must be between 0 and 200.")
    if not (0 <= potassium <= 300):
        raise ValueError("Potassium must be between 0 and 300.")
    if not (3.0 <= ph <= 10.0):
        raise ValueError("Soil pH must be between 3.0 and 10.0.")
    if not (0 <= moisture <= 100):
        raise ValueError("Soil moisture must be between 0 and 100%.")
    if not (-5 <= temperature <= 60):
        raise ValueError("Soil temperature must be between -5 and 60°C.")
    if organic_carbon is not None and not (0.0 <= organic_carbon <= 15.0):
        raise ValueError("Organic carbon must be between 0 and 15%.")

    allowed_sources = {"manual_lab_test", "iot_sensor", "demo_sample"}
    source = data_source if data_source in allowed_sources else "manual_lab_test"

    n_score, n_status = _score_band(nitrogen, 50, 110, 50)
    p_score, p_status = _score_band(phosphorus, 30, 65, 30)
    k_score, k_status = _score_band(potassium, 35, 80, 35)
    ph_score, ph_status = _score_band(ph, 6.0, 7.5, 2.0)
    m_score, m_status = _score_band(moisture, 40, 70, 35)
    t_score, t_status = _score_band(temperature, 18, 30, 15)

    weights = {"N": 0.20, "P": 0.16, "K": 0.16, "pH": 0.20, "Moisture": 0.16, "Temp": 0.12}
    if organic_carbon is not None:
        oc_score, oc_status = _score_band(organic_carbon, 0.5, 1.5, 0.6)
        overall_score = round(
            0.18 * n_score + 0.14 * p_score + 0.14 * k_score + 0.18 * ph_score
            + 0.14 * m_score + 0.10 * t_score + 0.12 * oc_score,
            1,
        )
    else:
        oc_score, oc_status = None, "Not Measured"
        overall_score = round(
            weights["N"] * n_score + weights["P"] * p_score + weights["K"] * k_score
            + weights["pH"] * ph_score + weights["Moisture"] * m_score + weights["Temp"] * t_score,
            1,
        )

    if overall_score >= 78:
        health_status = "Optimal"
    elif overall_score >= 58:
        health_status = "Moderate"
    else:
        health_status = "Needs Attention"

    # pH interpretation
    if ph < 5.5:
        ph_interpretation = "Strongly acidic — nutrient availability (especially P, Ca, Mg) may be restricted."
    elif ph < 6.0:
        ph_interpretation = "Moderately acidic — suitable for acid-tolerant crops like Potato or Rice; consider monitoring."
    elif ph <= 7.5:
        ph_interpretation = "Neutral to slightly acidic — ideal range for nutrient availability across most crops."
    elif ph <= 8.2:
        ph_interpretation = "Moderately alkaline — watch for micronutrient (iron/zinc) lock-out."
    else:
        ph_interpretation = "Strongly alkaline — soil reclamation and organic matter enrichment recommended."

    deficiencies: list[str] = []
    recommendations: list[str] = []

    if n_status == "Low":
        deficiencies.append("Nitrogen deficiency (Low N)")
        recommendations.append("Incorporate nitrogen-rich organic matter (compost, green manure) or rotate with legumes such as Soybean, Groundnut, or Lentil.")
    elif n_status == "High":
        recommendations.append("Nitrogen is elevated — avoid excess urea to prevent leaching and lush foliage susceptible to pests.")

    if p_status == "Low":
        deficiencies.append("Phosphorus deficiency (Low P)")
        recommendations.append("Apply soil-test-verified phosphatic amendments or well-rotted FYM/bone meal and maintain neutral pH for uptake.")

    if k_status == "Low":
        deficiencies.append("Potassium deficiency (Low K)")
        recommendations.append("Support root strength and drought resilience using organic compost or potassium-rich amendments per lab guidance.")

    if ph_status == "Low":
        deficiencies.append(f"Acidic soil pH ({ph:.1f})")
        recommendations.append("Consider agricultural lime after confirming buffer pH with a local soil testing laboratory.")
    elif ph_status == "High":
        deficiencies.append(f"Alkaline soil pH ({ph:.1f})")
        recommendations.append("Add gypsum (where sodicity is confirmed), elemental sulfur, or composted organic matter to gradually buffer pH.")

    if m_status == "Low":
        deficiencies.append("Low soil moisture")
        recommendations.append("Apply organic mulching and schedule early-morning drip irrigation to reduce evaporation losses.")
    elif m_status == "High":
        recommendations.append("Ensure adequate field drainage to prevent waterlogging and root-zone oxygen stress.")

    if organic_carbon is not None and oc_status == "Low":
        deficiencies.append("Low organic carbon (< 0.5%)")
        recommendations.append("Build soil organic matter using crop residue retention, cover crops, vermicompost, or farmyard manure.")

    if not recommendations:
        recommendations.append("Soil metrics are well balanced. Maintain fertility through regular crop rotation, mulching, and seasonal soil testing.")

    # Match suitable crops from catalog
    catalog = load_crop_catalog()
    scored_crops = []
    for cname, info in catalog.items():
        pts = 0
        if info["optimal_ph"][0] <= ph <= info["optimal_ph"][1]:
            pts += 25
        if info["optimal_n"][0] - 15 <= nitrogen <= info["optimal_n"][1] + 15:
            pts += 15
        if info["optimal_p"][0] - 12 <= phosphorus <= info["optimal_p"][1] + 12:
            pts += 15
        if info["optimal_k"][0] - 12 <= potassium <= info["optimal_k"][1] + 12:
            pts += 15
        if info["optimal_moisture"][0] - 12 <= moisture <= info["optimal_moisture"][1] + 12:
            pts += 15
        if info["optimal_temp"][0] - 4 <= temperature <= info["optimal_temp"][1] + 4:
            pts += 10
        if soil_type in info.get("preferred_soil_types", []):
            pts += 5
        scored_crops.append((pts, cname))
    scored_crops.sort(reverse=True)
    suitable_crops = [{"crop": name, "match_pct": pts} for pts, name in scored_crops[:5]]

    parameters = [
        {"name": "Nitrogen (N)", "value": nitrogen, "unit": "", "optimal": "50–110", "status": n_status, "score": n_score},
        {"name": "Phosphorus (P)", "value": phosphorus, "unit": "", "optimal": "30–65", "status": p_status, "score": p_score},
        {"name": "Potassium (K)", "value": potassium, "unit": "", "optimal": "35–80", "status": k_status, "score": k_score},
        {"name": "Soil pH", "value": ph, "unit": "pH", "optimal": "6.0–7.5", "status": ph_status, "score": ph_score},
        {"name": "Moisture", "value": moisture, "unit": "%", "optimal": "40–70%", "status": m_status, "score": m_score},
        {"name": "Temperature", "value": temperature, "unit": "°C", "optimal": "18–30°C", "status": t_status, "score": t_score},
    ]
    if organic_carbon is not None:
        parameters.append({
            "name": "Organic Carbon",
            "value": organic_carbon,
            "unit": "%",
            "optimal": "0.5–1.5%",
            "status": oc_status,
            "score": oc_score,
        })

    return {
        "data_source": source,
        "soil_type": soil_type,
        "health_score": overall_score,
        "health_status": health_status,
        "ph_interpretation": ph_interpretation,
        "parameters": parameters,
        "deficiencies": deficiencies,
        "recommendations": recommendations,
        "suitable_crops": suitable_crops,
    }
