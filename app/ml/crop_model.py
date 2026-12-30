"""Crop recommendation ML inference wrapper using saved joblib model."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import joblib
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent.parent
DEFAULT_MODELS_DIR = Path(__file__).resolve().parent / "saved_models"
DEFAULT_CATALOG_PATH = BASE_DIR / "datasets" / "crop_catalog.json"


class CropRecommender:
    """Lazy-loads saved Random Forest crop classifier and provides explanations."""

    def __init__(self, models_dir: Path | None = None, catalog_path: Path | None = None) -> None:
        self.models_dir = Path(models_dir) if models_dir else DEFAULT_MODELS_DIR
        self.catalog_path = Path(catalog_path) if catalog_path else DEFAULT_CATALOG_PATH
        self._model = None
        self._metrics: dict[str, Any] | None = None
        self._catalog: dict[str, Any] | None = None

    @property
    def model_path(self) -> Path:
        return self.models_dir / "crop_model.joblib"

    @property
    def metrics_path(self) -> Path:
        return self.models_dir / "crop_model_metrics.json"

    def load(self) -> bool:
        if self._model is not None:
            return True
        if not self.model_path.exists():
            return False
        self._model = joblib.load(self.model_path)
        if self.metrics_path.exists():
            self._metrics = json.loads(self.metrics_path.read_text(encoding="utf-8"))
        return True

    def get_metrics(self) -> dict[str, Any] | None:
        if self._metrics is None and self.metrics_path.exists():
            self._metrics = json.loads(self.metrics_path.read_text(encoding="utf-8"))
        return self._metrics

    def _get_catalog(self) -> dict[str, Any]:
        if self._catalog is None and self.catalog_path.exists():
            self._catalog = json.loads(self.catalog_path.read_text(encoding="utf-8"))
        return self._catalog or {}

    @staticmethod
    def _validate_inputs(
        nitrogen: float,
        phosphorus: float,
        potassium: float,
        ph: float,
        temperature: float,
        humidity: float,
        rainfall: float,
    ) -> None:
        checks = [
            ("Nitrogen (N)", nitrogen, 0.0, 300.0),
            ("Phosphorus (P)", phosphorus, 0.0, 200.0),
            ("Potassium (K)", potassium, 0.0, 300.0),
            ("Soil pH", ph, 3.0, 10.0),
            ("Temperature", temperature, -5.0, 55.0),
            ("Humidity", humidity, 1.0, 100.0),
            ("Rainfall", rainfall, 0.0, 600.0),
        ]
        for label, value, lo, hi in checks:
            if value is None or not (lo <= float(value) <= hi):
                raise ValueError(f"{label} must be between {lo} and {hi}.")

    def _explain_crop(self, crop_name: str, values: dict[str, Any]) -> list[str]:
        info = self._get_catalog().get(crop_name)
        if not info:
            return ["Recommended based on overall similarity to training dataset patterns."]

        notes = []
        param_map = [
            ("N", "optimal_n", "Nitrogen", ""),
            ("P", "optimal_p", "Phosphorus", ""),
            ("K", "optimal_k", "Potassium", ""),
            ("ph", "optimal_ph", "Soil pH", ""),
            ("temperature", "optimal_temp", "Temperature", "°C"),
            ("humidity", "optimal_humidity", "Humidity", "%"),
            ("rainfall", "optimal_rainfall", "Rainfall", " mm"),
        ]
        matches = []
        adjustments = []
        for key, opt_key, label, unit in param_map:
            lo, hi = info[opt_key]
            val = float(values[key])
            if lo <= val <= hi:
                matches.append(f"{label} ({val:g}{unit})")
            elif val < lo:
                adjustments.append(f"{label} is slightly low (optimal {lo}–{hi}{unit})")
            else:
                adjustments.append(f"{label} is above typical range (optimal {lo}–{hi}{unit})")

        if matches:
            notes.append(f"Well-matched conditions: {', '.join(matches[:4])}.")
        soil = values.get("soil_type", "")
        if soil in info.get("preferred_soil_types", []):
            notes.append(f"{soil} soil is a preferred soil type for {crop_name}.")
        if adjustments:
            notes.append("Considerations: " + "; ".join(adjustments[:2]) + ".")
        return notes

    def predict_crops(
        self,
        nitrogen: float,
        phosphorus: float,
        potassium: float,
        ph: float,
        temperature: float,
        humidity: float,
        rainfall: float,
        soil_type: str = "Loamy",
        top_k: int = 3,
    ) -> dict[str, Any]:
        """Return top-k crop recommendations with authentic model probabilities."""
        self._validate_inputs(nitrogen, phosphorus, potassium, ph, temperature, humidity, rainfall)
        if not self.load():
            raise RuntimeError(
                "Crop recommendation model is not trained yet. Run 'python scripts/train_models.py' first."
            )

        clean_soil = (soil_type or "Loamy").strip()
        row = {
            "N": float(nitrogen),
            "P": float(phosphorus),
            "K": float(potassium),
            "temperature": float(temperature),
            "humidity": float(humidity),
            "ph": float(ph),
            "rainfall": float(rainfall),
            "soil_type": clean_soil,
        }
        frame = pd.DataFrame([row])

        proba = self._model.predict_proba(frame)[0]
        classes = self._model.classes_
        ranked_idx = proba.argsort()[::-1][:top_k]

        recommendations = []
        catalog = self._get_catalog()
        for idx in ranked_idx:
            crop_name = str(classes[idx])
            confidence = round(float(proba[idx]), 4)
            info = catalog.get(crop_name, {})
            recommendations.append({
                "crop": crop_name,
                "probability": confidence,
                "confidence_pct": round(confidence * 100.0, 1),
                "family": info.get("family", "—"),
                "is_legume": bool(info.get("is_legume", False)),
                "maturity_range": (
                    f"{info['maturity_days']['min_total']}–{info['maturity_days']['max_total']} days"
                    if "maturity_days" in info else "—"
                ),
                "reasons": self._explain_crop(crop_name, row),
            })

        return {
            "recommendations": recommendations,
            "top_crop": recommendations[0]["crop"] if recommendations else "",
            "top_confidence": recommendations[0]["probability"] if recommendations else 0.0,
            "model_metrics": self.get_metrics(),
            "inputs": row,
        }


crop_recommender = CropRecommender()
