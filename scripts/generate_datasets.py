"""Generate reproducible starter agricultural datasets for Soil Whisperer.

Because original CSV files (crops.csv, ml11.csv) were not included in the
uploaded documentation package, this script generates deterministic,
agronomically grounded starter datasets derived from:
  - FAO-56 / Soil Whisperer IEEE Paper Table 3 & 4 crop stage and Kc parameters
  - Blaney-Criddle reference evapotranspiration: ETo = p * (0.46 * T + 8.13)
  - ICAR-inspired optimal N-P-K, pH, moisture, and climate ranges

External real-world datasets (e.g., Kaggle Crop Recommendation CSV or IoT field
logs) can replace datasets/crops.csv and datasets/ml11.csv directly, provided
required columns are preserved (see datasets/README.md).
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parent.parent
DATASETS_DIR = ROOT_DIR / "datasets"
CATALOG_PATH = DATASETS_DIR / "crop_catalog.json"

ALL_SOIL_TYPES = ["Loamy", "Sandy Loam", "Clayey", "Clay Loam", "Alluvial", "Black", "Red"]

# Mean daily percentage of annual daytime hours (p) for ~13°N latitude (South India)
BLANEY_CRIDDLE_P_13N = {
    1: 0.26, 2: 0.27, 3: 0.27, 4: 0.28, 5: 0.29, 6: 0.29,
    7: 0.29, 8: 0.28, 9: 0.28, 10: 0.27, 11: 0.26, 12: 0.26,
}


def blaney_criddle_eto(temp_c: float, month: int = 4) -> float:
    p = BLANEY_CRIDDLE_P_13N.get(month, 0.27)
    return max(0.5, round(p * (0.46 * temp_c + 8.13), 2))


def generate_crops_dataset(catalog: dict, rng: np.random.Generator, samples_per_crop: int = 100) -> pd.DataFrame:
    rows = []
    for crop_name, info in catalog.items():
        preferred_soils = info["preferred_soil_types"]
        soil_probs = np.array([0.85 / len(preferred_soils) if s in preferred_soils else 0.15 / (len(ALL_SOIL_TYPES) - len(preferred_soils)) for s in ALL_SOIL_TYPES])
        soil_probs = soil_probs / soil_probs.sum()

        def sample_range(bounds, noise_scale=0.14, clip_min=None, clip_max=None):
            lo, hi = bounds
            mean = (lo + hi) / 2.0
            std = max((hi - lo) / 2.6, 0.2) * (1.0 + noise_scale)
            vals = rng.normal(mean, std, size=samples_per_crop)
            if clip_min is not None:
                vals = np.clip(vals, clip_min, None)
            if clip_max is not None:
                vals = np.clip(vals, None, clip_max)
            return vals

        n_vals = sample_range(info["optimal_n"], 0.18, 0, 200)
        p_vals = sample_range(info["optimal_p"], 0.18, 5, 145)
        k_vals = sample_range(info["optimal_k"], 0.18, 5, 205)
        temp_vals = sample_range(info["optimal_temp"], 0.22, 8, 44)
        hum_vals = sample_range(info["optimal_humidity"], 0.20, 12, 99)
        ph_vals = sample_range(info["optimal_ph"], 0.16, 4.0, 9.0)
        rain_vals = sample_range(info["optimal_rainfall"], 0.25, 15, 340)
        soils = rng.choice(ALL_SOIL_TYPES, size=samples_per_crop, p=soil_probs)

        for i in range(samples_per_crop):
            rows.append({
                "N": round(float(n_vals[i]), 1),
                "P": round(float(p_vals[i]), 1),
                "K": round(float(k_vals[i]), 1),
                "temperature": round(float(temp_vals[i]), 2),
                "humidity": round(float(hum_vals[i]), 2),
                "ph": round(float(ph_vals[i]), 2),
                "rainfall": round(float(rain_vals[i]), 2),
                "soil_type": str(soils[i]),
                "label": crop_name,
            })

    df = pd.DataFrame(rows).sample(frac=1.0, random_state=42).reset_index(drop=True)
    return df


def generate_irrigation_dataset(catalog: dict, rng: np.random.Generator, n_rows: int = 3200) -> pd.DataFrame:
    crop_names = list(catalog.keys())
    soil_retention_factor = {
        "Sandy Loam": 0.85,
        "Loamy": 1.00,
        "Alluvial": 1.02,
        "Red": 0.92,
        "Clay Loam": 1.08,
        "Black": 1.12,
        "Clayey": 1.15,
    }

    rows = []
    for _ in range(n_rows):
        crop = str(rng.choice(crop_names))
        info = catalog[crop]
        soil_type = str(rng.choice(ALL_SOIL_TYPES))
        retention = soil_retention_factor[soil_type]

        opt_m_lo, opt_m_hi = info["optimal_moisture"]
        expected_moisture = float(np.clip(rng.uniform(opt_m_lo, opt_m_hi), 25, 92))
        soil_moisture = float(np.clip(rng.uniform(12, 92), 5, 98))
        temperature = float(np.clip(rng.normal(27.5, 6.2), 10, 44))
        humidity = float(np.clip(rng.normal(62.0, 18.0), 15, 98))
        # Bimodal rainfall: mostly dry/light with occasional rainy days
        if rng.random() < 0.62:
            rainfall = float(rng.exponential(1.2))
        else:
            rainfall = float(rng.uniform(3.0, 38.0))
        rainfall = round(min(rainfall, 65.0), 2)
        days_since = int(np.clip(rng.integers(0, 15), 0, 21))
        month = int(rng.integers(1, 13))

        stage = str(rng.choice(["initial", "development", "mid_season", "late_season"], p=[0.2, 0.25, 0.35, 0.2]))
        kc = info["kc_stages"][stage]
        eto = blaney_criddle_eto(temperature, month=month)
        etc = kc * eto

        # Soil-water balance deficit score with realistic environmental noise
        moisture_deficit = expected_moisture - soil_moisture
        effective_rain = rainfall * 0.65 * retention
        humidity_adj = (60.0 - humidity) * 0.06
        demand_score = (
            moisture_deficit * 0.95
            + etc * 1.15
            + days_since * 0.85
            + humidity_adj
            - effective_rain * 1.10
            + float(rng.normal(0.0, 3.2))
        )

        # Heavy recent rain or saturated soil suppresses irrigation
        if rainfall >= 20.0 and soil_moisture >= expected_moisture - 10.0:
            watering_required = 0
        elif soil_moisture >= expected_moisture + 6.0:
            watering_required = 0
        else:
            watering_required = int(demand_score > 7.0)

        if watering_required == 1:
            base_mm = max(2.0, moisture_deficit * 0.48 + etc * 0.90 + days_since * 0.35 - effective_rain * 0.45)
            water_mm = round(float(np.clip(base_mm / retention + rng.normal(0.0, 1.1), 2.0, 40.0)), 2)
        else:
            water_mm = 0.0

        rows.append({
            "crop": crop,
            "soil_moisture": round(soil_moisture, 1),
            "expected_moisture": round(expected_moisture, 1),
            "temperature": round(temperature, 1),
            "rainfall": rainfall,
            "humidity": round(humidity, 1),
            "days_since_last_irrigation": days_since,
            "soil_type": soil_type,
            "eto_mm_day": eto,
            "watering_required": watering_required,
            "recommended_water_mm": water_mm,
        })

    return pd.DataFrame(rows)


def main() -> None:
    DATASETS_DIR.mkdir(parents=True, exist_ok=True)
    with CATALOG_PATH.open("r", encoding="utf-8") as f:
        catalog = json.load(f)

    rng = np.random.default_rng(42)
    crops_df = generate_crops_dataset(catalog, rng, samples_per_crop=100)
    irrigation_df = generate_irrigation_dataset(catalog, rng, n_rows=3200)

    crops_path = DATASETS_DIR / "crops.csv"
    ml11_path = DATASETS_DIR / "ml11.csv"
    crops_df.to_csv(crops_path, index=False)
    irrigation_df.to_csv(ml11_path, index=False)

    print(f"Generated {crops_path} -> {len(crops_df)} rows, {crops_df['label'].nunique()} crops")
    print(f"Generated {ml11_path} -> {len(irrigation_df)} rows, watering_required rate={irrigation_df['watering_required'].mean():.2%}")


if __name__ == "__main__":
    main()
