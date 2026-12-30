"""Smart Irrigation ML inference wrapper and Blaney-Criddle ETo calculator.

Preserves and upgrades Soil Whisperer's core IEEE paper / finalml.py workflow:
  - Dynamic reference evapotranspiration (ETo) via Blaney-Criddle: ETo = p * (0.46 * T + 8.13)
  - Random Forest classification for watering required / not required
  - Random Forest regression for estimated irrigation water depth (mm)
  - Lazy model loading via joblib (never retrains inside Flask requests)
  - Explicit handling and warnings for unknown crops
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

import joblib
import pandas as pd

DEFAULT_MODELS_DIR = Path(__file__).resolve().parent / "saved_models"

# Standard FAO mean daily percentage of annual daytime hours (p) by latitude band & month (Jan..Dec)
BLANEY_CRIDDLE_P_TABLE: dict[int, list[float]] = {
    0:  [0.27, 0.27, 0.27, 0.27, 0.27, 0.27, 0.27, 0.27, 0.27, 0.27, 0.27, 0.27],
    10: [0.26, 0.27, 0.27, 0.28, 0.28, 0.29, 0.29, 0.28, 0.28, 0.27, 0.26, 0.26],
    20: [0.25, 0.26, 0.27, 0.28, 0.30, 0.30, 0.30, 0.29, 0.28, 0.26, 0.25, 0.25],
    30: [0.24, 0.25, 0.27, 0.29, 0.31, 0.32, 0.31, 0.30, 0.28, 0.26, 0.24, 0.23],
    35: [0.23, 0.25, 0.27, 0.29, 0.31, 0.32, 0.32, 0.30, 0.28, 0.25, 0.23, 0.22],
    40: [0.22, 0.24, 0.27, 0.30, 0.32, 0.34, 0.33, 0.31, 0.28, 0.25, 0.22, 0.21],
}


def calculate_blaney_criddle_eto(
    temperature_c: float,
    month: int | None = None,
    latitude_deg: float = 13.0,
) -> float:
    """Compute reference crop evapotranspiration (ETo, mm/day) using Blaney-Criddle.

    Formula: ETo = p * (0.46 * T_mean + 8.13)
    """
    m = int(month) if month is not None else datetime.now().month
    m = max(1, min(12, m))
    abs_lat = abs(float(latitude_deg))
    nearest_band = min(BLANEY_CRIDDLE_P_TABLE.keys(), key=lambda b: abs(b - abs_lat))
    p = BLANEY_CRIDDLE_P_TABLE[nearest_band][m - 1]
    eto = p * (0.46 * float(temperature_c) + 8.13)
    return round(max(0.5, eto), 2)


class IrrigationPredictor:
    """Lazy-loads saved Random Forest irrigation classifier and volume regressor."""

    def __init__(self, models_dir: Path | None = None) -> None:
        self.models_dir = Path(models_dir) if models_dir else DEFAULT_MODELS_DIR
        self._classifier = None
        self._regressor = None
        self._metrics: dict[str, Any] | None = None

    @property
    def classifier_path(self) -> Path:
        return self.models_dir / "irrigation_model.joblib"

    @property
    def regressor_path(self) -> Path:
        return self.models_dir / "irrigation_volume_model.joblib"

    @property
    def metrics_path(self) -> Path:
        return self.models_dir / "irrigation_model_metrics.json"

    def load(self) -> bool:
        if self._classifier is not None:
            return True
        if not self.classifier_path.exists():
            return False
        self._classifier = joblib.load(self.classifier_path)
        if self.regressor_path.exists():
            self._regressor = joblib.load(self.regressor_path)
        if self.metrics_path.exists():
            self._metrics = json.loads(self.metrics_path.read_text(encoding="utf-8"))
        return True

    def get_metrics(self) -> dict[str, Any] | None:
        if self._metrics is None and self.metrics_path.exists():
            self._metrics = json.loads(self.metrics_path.read_text(encoding="utf-8"))
        return self._metrics

    def known_crops(self) -> list[str]:
        metrics = self.get_metrics()
        if metrics and "known_crops" in metrics:
            return list(metrics["known_crops"])
        return []

    @staticmethod
    def _validate_inputs(
        soil_moisture: float,
        expected_moisture: float,
        temperature: float,
        rainfall: float,
        humidity: float,
        days_since_last_irrigation: int,
    ) -> None:
        checks = [
            ("Soil moisture", soil_moisture, 0.0, 100.0),
            ("Expected moisture", expected_moisture, 0.0, 100.0),
            ("Temperature", temperature, -10.0, 60.0),
            ("Rainfall", rainfall, 0.0, 500.0),
            ("Humidity", humidity, 0.0, 100.0),
            ("Days since last irrigation", days_since_last_irrigation, 0, 60),
        ]
        for label, value, lo, hi in checks:
            if value is None or not (lo <= float(value) <= hi):
                raise ValueError(f"{label} must be between {lo} and {hi}.")

    def predict_irrigation(
        self,
        crop: str,
        soil_moisture: float,
        expected_moisture: float,
        temperature: float,
        rainfall: float,
        humidity: float,
        days_since_last_irrigation: int,
        soil_type: str = "Loamy",
        month: int | None = None,
        latitude_deg: float = 13.0,
    ) -> dict[str, Any]:
        """Predict whether irrigation is needed, recommended depth (mm), and timing."""
        clean_crop = (crop or "").strip()
        if not clean_crop:
            raise ValueError("Crop name is required.")

        self._validate_inputs(
            soil_moisture,
            expected_moisture,
            temperature,
            rainfall,
            humidity,
            days_since_last_irrigation,
        )

        if not self.load():
            raise RuntimeError(
                "Irrigation model is not trained yet. Run 'python scripts/train_models.py' first."
            )

        clean_soil = (soil_type or "Loamy").strip()
        known = self.known_crops()
        warning_message = ""
        matched_crop = clean_crop
        if known:
            lookup = {c.lower(): c for c in known}
            if clean_crop.lower() in lookup:
                matched_crop = lookup[clean_crop.lower()]
            else:
                warning_message = (
                    f"'{clean_crop}' was not present in the irrigation training dataset "
                    f"({len(known)} trained crops). Prediction uses general soil-weather features "
                    "and should be verified against local field conditions."
                )

        eto = calculate_blaney_criddle_eto(temperature, month=month, latitude_deg=latitude_deg)
        row = {
            "crop": matched_crop,
            "soil_moisture": float(soil_moisture),
            "expected_moisture": float(expected_moisture),
            "temperature": float(temperature),
            "rainfall": float(rainfall),
            "humidity": float(humidity),
            "days_since_last_irrigation": int(days_since_last_irrigation),
            "soil_type": clean_soil,
            "eto_mm_day": eto,
        }
        frame = pd.DataFrame([row])

        proba_vec = self._classifier.predict_proba(frame)[0]
        pred_label = int(self._classifier.predict(frame)[0])
        watering_required = bool(pred_label == 1)
        confidence = round(float(proba_vec[pred_label]), 4)

        recommended_water_mm = 0.0
        if watering_required:
            if self._regressor is not None:
                est = float(self._regressor.predict(frame)[0])
                recommended_water_mm = round(max(1.5, est), 1)
            else:
                deficit = max(0.0, float(expected_moisture) - float(soil_moisture))
                recommended_water_mm = round(max(2.0, deficit * 0.45 + eto * 0.7), 1)

        if watering_required:
            if float(temperature) >= 32.0:
                suggested_time = "Early Morning (05:30 – 07:00) or Dusk (18:00 – 19:30)"
            elif float(humidity) >= 80.0:
                suggested_time = "Mid-Morning (07:30 – 09:00) to limit fungal leaf wetness"
            else:
                suggested_time = "Early Morning (06:00 – 08:00)"
        else:
            suggested_time = "No watering scheduled — re-check soil moisture in 24 hours"

        deficit_val = round(float(expected_moisture) - float(soil_moisture), 1)
        reason_parts = []
        if deficit_val > 0:
            reason_parts.append(
                f"Soil moisture ({float(soil_moisture):.1f}%) is {deficit_val:.1f}% below the target ({float(expected_moisture):.1f}%)"
            )
        else:
            reason_parts.append(
                f"Soil moisture ({float(soil_moisture):.1f}%) meets or exceeds the target ({float(expected_moisture):.1f}%)"
            )
        reason_parts.append(f"Blaney-Criddle ETo is {eto:.2f} mm/day at {float(temperature):.1f}°C")
        if float(rainfall) >= 10.0:
            reason_parts.append(f"recent/expected rainfall ({float(rainfall):.1f} mm) reduces irrigation demand")
        elif float(rainfall) > 0:
            reason_parts.append(f"light rainfall ({float(rainfall):.1f} mm) partially offsets water loss")
        else:
            reason_parts.append("no recent rainfall recorded")
        reason_parts.append(f"{int(days_since_last_irrigation)} day(s) since last irrigation")

        reason = "; ".join(reason_parts) + "."
        recommendation = (
            f"Irrigate {clean_crop} with approximately {recommended_water_mm:.1f} mm of water "
            f"(~{recommended_water_mm:.1f} L/m²)."
            if watering_required
            else f"Hold irrigation for {clean_crop}. Current soil moisture and weather conditions are adequate."
        )

        return {
            "watering_required": watering_required,
            "confidence": confidence,
            "confidence_pct": round(confidence * 100.0, 1),
            "recommended_water_mm": recommended_water_mm,
            "eto_mm_day": eto,
            "suggested_time": suggested_time,
            "recommendation": recommendation,
            "reason": reason,
            "warning_message": warning_message,
            "model_metrics": self.get_metrics(),
            "inputs": row,
        }


irrigation_predictor = IrrigationPredictor()
