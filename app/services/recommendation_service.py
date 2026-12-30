"""Agricultural recommendation services: Fertilizer, Crop Rotation, and Harvest Prediction."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from app.services.soil_service import load_crop_catalog


def _nutrient_status(val: float, opt_range: list[float]) -> tuple[str, float]:
    lo, hi = float(opt_range[0]), float(opt_range[1])
    if val < lo:
        return "Low", round(max(10.0, (val / max(lo, 1.0)) * 75.0), 1)
    if val > hi:
        return "High", 100.0
    return "Optimal", round(75.0 + ((val - lo) / max(hi - lo, 1.0)) * 25.0, 1)


def recommend_fertilizer(
    crop_name: str,
    nitrogen: float,
    phosphorus: float,
    potassium: float,
    ph: float,
    growth_stage: str = "Vegetative",
    has_lab_test: bool = False,
) -> dict[str, Any]:
    """Recommend fertilizer categories (never unverified dosages without a lab test)."""
    catalog = load_crop_catalog()
    info = catalog.get(crop_name)

    opt_n = info["optimal_n"] if info else [50, 100]
    opt_p = info["optimal_p"] if info else [30, 60]
    opt_k = info["optimal_k"] if info else [30, 65]
    opt_ph = info["optimal_ph"] if info else [6.0, 7.2]

    n_stat, n_pct = _nutrient_status(nitrogen, opt_n)
    p_stat, p_pct = _nutrient_status(phosphorus, opt_p)
    k_stat, k_pct = _nutrient_status(potassium, opt_k)
    ph_stat, ph_pct = _nutrient_status(ph, opt_ph)

    categories: list[str] = []
    reasons: list[str] = []
    guidance_points: list[str] = []

    if n_stat == "Low":
        if info and info.get("is_legume"):
            categories.append("Bio-fertilizer / Starter Organic Nitrogen")
            reasons.append(f"{crop_name} is a legume (nitrogen fixer); Rhizobium inoculants and light starter nutrition are preferred over heavy urea.")
        else:
            categories.append("Nitrogenous Fertilizer Category (e.g., Urea / Ammonium Sulfate / Compost)")
            reasons.append(f"Nitrogen ({nitrogen:g}) is below {crop_name}'s typical range ({opt_n[0]}–{opt_n[1]}).")
    if p_stat == "Low":
        categories.append("Phosphatic Fertilizer Category (e.g., SSP / DAP / Rock Phosphate)")
        reasons.append(f"Phosphorus ({phosphorus:g}) is below {crop_name}'s typical range ({opt_p[0]}–{opt_p[1]}).")
    if k_stat == "Low":
        categories.append("Potassic Fertilizer Category (e.g., MOP / SOP / Wood Ash Compost)")
        reasons.append(f"Potassium ({potassium:g}) is below {crop_name}'s typical range ({opt_k[0]}–{opt_k[1]}).")

    if ph_stat == "Low":
        categories.append("pH Amendment — Agricultural Lime (pending lab buffer test)")
        reasons.append(f"Soil pH ({ph:.1f}) is more acidic than {crop_name}'s preferred range ({opt_ph[0]}–{opt_ph[1]}).")
    elif ph_stat == "High":
        categories.append("pH Amendment — Organic Matter / Gypsum (if sodic)")
        reasons.append(f"Soil pH ({ph:.1f}) is more alkaline than {crop_name}'s preferred range ({opt_ph[0]}–{opt_ph[1]}).")

    if not categories:
        categories.append("Balanced Maintenance & Organic Matter")
        reasons.append(f"Observed N-P-K and pH values fall within {crop_name}'s typical agronomic ranges.")

    stage_lower = growth_stage.lower()
    if "basal" in stage_lower or "sowing" in stage_lower or "initial" in stage_lower:
        guidance_points.append("At sowing/initial stage, prioritize root establishment (phosphorus and well-decomposed organic manure).")
    elif "vegetative" in stage_lower or "development" in stage_lower:
        guidance_points.append("During active vegetative growth, nitrogen demand peaks — consider split applications to minimize leaching.")
    elif "flower" in stage_lower or "mid" in stage_lower or "fruit" in stage_lower:
        guidance_points.append("During flowering and fruiting, balanced phosphorus and potassium support blossom retention and grain/fruit filling.")
    else:
        guidance_points.append("During late maturity, limit nitrogen inputs to avoid delaying harvest or softening storage tissues.")

    if has_lab_test:
        guidance_points.append(
            "Even with lab test values entered, confirm final application rates (kg/acre) against your state agricultural extension / Soil Health Card recommendation for your specific variety."
        )
    else:
        guidance_points.append(
            "Exact fertilizer quantities are intentionally withheld because no verified laboratory soil test was confirmed. Submit a lab Soil Health Card test before applying synthetic fertilizers."
        )

    precautions = (
        "Avoid applying synthetic fertilizers right before heavy rainfall to prevent runoff and waterway contamination. "
        "Keep granular fertilizers from direct leaf/stem contact, water lightly after application where appropriate, "
        "and store inputs in a dry place away from children and livestock."
    )

    return {
        "crop_name": crop_name,
        "growth_stage": growth_stage,
        "has_lab_test": bool(has_lab_test),
        "recommended_category": " + ".join(categories),
        "categories": categories,
        "nutrient_status": {
            "N": {"value": nitrogen, "optimal": f"{opt_n[0]}–{opt_n[1]}", "status": n_stat, "pct": n_pct},
            "P": {"value": phosphorus, "optimal": f"{opt_p[0]}–{opt_p[1]}", "status": p_stat, "pct": p_pct},
            "K": {"value": potassium, "optimal": f"{opt_k[0]}–{opt_k[1]}", "status": k_stat, "pct": k_pct},
            "pH": {"value": ph, "optimal": f"{opt_ph[0]}–{opt_ph[1]}", "status": ph_stat, "pct": ph_pct},
        },
        "reason": " ".join(reasons),
        "guidance": " ".join(guidance_points),
        "precautions": precautions,
    }


def plan_crop_rotation(
    current_crop: str,
    soil_type: str | None = None,
    season: str = "Next Season",
) -> dict[str, Any]:
    """Build a botanical-family-aware crop rotation plan and 3-cycle timeline."""
    catalog = load_crop_catalog()
    info = catalog.get(current_crop)
    if not info:
        return {
            "current_crop": current_crop,
            "current_family": "Unknown",
            "is_legume": False,
            "season": season,
            "suggestions": [
                {
                    "crop": "Soybean",
                    "family": "Fabaceae",
                    "is_legume": True,
                    "root_depth": "medium",
                    "reason": "General legume rotation restores soil nitrogen; verify suitability with your local agricultural extension office.",
                    "soil_match": True,
                }
            ],
            "timeline": [
                {"cycle": "Cycle 1 (Current)", "crop": current_crop, "family": "Unknown", "focus": "Active crop"},
                {"cycle": "Cycle 2 (Recommended)", "crop": "Soybean", "family": "Fabaceae", "focus": "Legume nitrogen restoration"},
                {"cycle": "Cycle 3 (Follow-up)", "crop": "Wheat", "family": "Poaceae", "focus": "Cereal residue & moisture balance"},
            ],
            "local_note": "Because this crop was not in the built-in catalog, consult local extension guidance for climate and disease compatibility.",
        }

    suggestions = []
    for item in info.get("rotation_next", []):
        next_name = item["crop"]
        n_info = catalog.get(next_name, {})
        soil_match = (not soil_type) or (soil_type in n_info.get("preferred_soil_types", []))
        suggestions.append({
            "crop": next_name,
            "family": n_info.get("family", "—"),
            "is_legume": bool(n_info.get("is_legume", False)),
            "root_depth": n_info.get("root_depth", "—"),
            "maturity_range": (
                f"{n_info['maturity_days']['min_total']}–{n_info['maturity_days']['max_total']} days"
                if "maturity_days" in n_info else "—"
            ),
            "reason": item["reason"],
            "soil_match": soil_match,
        })

    # Prefer soil-compatible suggestions first while preserving order
    suggestions.sort(key=lambda s: (not s["soil_match"], not s["is_legume"] and not info.get("is_legume", False)))

    top_next = suggestions[0]["crop"] if suggestions else "Soybean"
    top_next_info = catalog.get(top_next, {})
    third_crop_candidates = [c["crop"] for c in top_next_info.get("rotation_next", []) if c["crop"] != current_crop]
    third_crop = third_crop_candidates[0] if third_crop_candidates else ("Maize" if info.get("is_legume") else "Carrot")
    third_info = catalog.get(third_crop, {})

    timeline = [
        {
            "cycle": "Cycle 1 (Current)",
            "crop": current_crop,
            "family": info["family"],
            "focus": "Legume N-fixer" if info.get("is_legume") else f"{info['root_depth'].title()}-root feeder",
        },
        {
            "cycle": f"Cycle 2 ({season})",
            "crop": top_next,
            "family": top_next_info.get("family", "—"),
            "focus": "Legume nitrogen restoration" if top_next_info.get("is_legume") else "Break pest & disease cycle",
        },
        {
            "cycle": "Cycle 3 (Following)",
            "crop": third_crop,
            "family": third_info.get("family", "—"),
            "focus": "Deep nutrient balancing & soil structure" if third_info.get("root_depth") == "deep" else "Diversify botanical family",
        },
    ]

    principles = [
        f"Family Break: Rotate out of {info['family']} to reduce host-specific soil pests and fungal/bacterial diseases.",
        "Legume Integration: Include a Fabaceae crop (e.g., Soybean, Groundnut, Lentil, Pea) at least once every 2–3 cycles to support biological nitrogen fixation.",
        "Root Depth Diversity: Alternate shallow-, medium-, and deep-rooted crops to utilize water and nutrients across soil horizons.",
    ]

    return {
        "current_crop": current_crop,
        "current_family": info["family"],
        "is_legume": bool(info.get("is_legume", False)),
        "season": season,
        "suggestions": suggestions,
        "timeline": timeline,
        "principles": principles,
        "local_note": "Rotation suitability depends on local monsoon timing, irrigation availability, market demand, and regional pest pressures — confirm with local agronomy advisories.",
    }


def predict_harvest(
    crop_name: str,
    sowing_date: date,
    variety: str = "",
    location: str = "",
    growing_conditions: str = "normal",
) -> dict[str, Any]:
    """Estimate harvest window and FAO growth stages (always presented as estimates)."""
    catalog = load_crop_catalog()
    info = catalog.get(crop_name)

    if info and "maturity_days" in info:
        md = info["maturity_days"]
        min_days = int(md["min_total"])
        max_days = int(md["max_total"])
        stages_min = md["stages_min"]
        stages_max = md["stages_max"]
        source = md.get("source", "FAO-56")
        indicators = info.get("harvest_indicators", [])
    else:
        min_days, max_days = 100, 130
        stages_min = {"initial": 20, "development": 25, "mid_season": 35, "late_season": 20}
        stages_max = {"initial": 25, "development": 30, "mid_season": 50, "late_season": 25}
        source = "General fallback (crop not found in built-in catalog)"
        indicators = ["Inspect visual maturity cues and seed/fruit firmness specific to your local variety."]

    # Transparent adjustment for cool or warm growing conditions
    cond = (growing_conditions or "normal").lower().strip()
    adj_days = 0
    cond_note = "Normal conditions — using baseline FAO maturity window."
    if cond == "cool":
        adj_days = 10
        cond_note = "Cooler-than-normal conditions typically slow thermal accumulation (+10 day estimate adjustment)."
    elif cond == "warm":
        adj_days = -7
        cond_note = "Warmer-than-normal conditions can accelerate development (-7 day estimate adjustment)."
    elif cond == "water_stress":
        adj_days = -5
        cond_note = "Water stress may trigger early senescence (-5 day adjustment); yield/quality should be inspected closely."

    adj_min = max(30, min_days + adj_days)
    adj_max = max(adj_min + 7, max_days + adj_days)
    mid_days = int(round((adj_min + adj_max) / 2.0))

    expected_date = sowing_date + timedelta(days=mid_days)
    earliest_date = sowing_date + timedelta(days=adj_min)
    latest_date = sowing_date + timedelta(days=adj_max)

    today = date.today()
    days_elapsed = (today - sowing_date).days
    days_remaining = (expected_date - today).days

    # Midpoint stage durations
    stage_defs = [
        ("Initial", int(round((stages_min["initial"] + stages_max["initial"]) / 2.0))),
        ("Crop Development", int(round((stages_min["development"] + stages_max["development"]) / 2.0))),
        ("Mid-Season", int(round((stages_min["mid_season"] + stages_max["mid_season"]) / 2.0))),
        ("Late Season", int(round((stages_min["late_season"] + stages_max["late_season"]) / 2.0))),
    ]
    total_stage_days = sum(d for _, d in stage_defs) or mid_days

    cursor = 0
    timeline_stages = []
    current_stage = "Not Yet Sown" if days_elapsed < 0 else "Ready for Harvest"
    for name, dur in stage_defs:
        start_d = cursor
        end_d = cursor + dur
        cursor = end_d
        pct = round((dur / total_stage_days) * 100.0, 1)
        if days_elapsed < start_d:
            state = "upcoming"
        elif days_elapsed <= end_d:
            state = "current"
            current_stage = name
        else:
            state = "completed"
        timeline_stages.append({
            "name": name,
            "days": dur,
            "width_pct": pct,
            "state": state,
            "start_date": (sowing_date + timedelta(days=start_d)).isoformat(),
            "end_date": (sowing_date + timedelta(days=end_d)).isoformat(),
        })

    if days_elapsed < 0:
        progress_pct = 0.0
    else:
        progress_pct = round(min(100.0, max(0.0, (days_elapsed / max(total_stage_days, 1)) * 100.0)), 1)

    readiness_guidance = (
        f"Estimated harvest window: {earliest_date.strftime('%b %d, %Y')} to {latest_date.strftime('%b %d, %Y')} "
        f"(midpoint {expected_date.strftime('%b %d, %Y')}). Actual harvest depends on cultivar genetics, "
        "photoperiod, temperature, and field moisture. Always verify visual readiness indicators before harvesting."
    )

    return {
        "crop_name": crop_name,
        "variety": variety.strip(),
        "location": location.strip(),
        "sowing_date": sowing_date,
        "estimated_min_days": adj_min,
        "estimated_max_days": adj_max,
        "midpoint_days": mid_days,
        "earliest_harvest_date": earliest_date,
        "latest_harvest_date": latest_date,
        "expected_harvest_date": expected_date,
        "days_elapsed": days_elapsed,
        "days_remaining": days_remaining,
        "current_stage": current_stage,
        "progress_pct": progress_pct,
        "timeline_stages": timeline_stages,
        "growing_conditions": cond,
        "condition_note": cond_note,
        "source": source,
        "harvest_indicators": indicators,
        "readiness_guidance": readiness_guidance,
    }
