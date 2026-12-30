"""Offline ML training pipeline for Soil Whisperer.

Trains and evaluates:
  1. Crop Recommendation RandomForestClassifier (from datasets/crops.csv)
  2. Smart Irrigation RandomForestClassifier + RandomForestRegressor (from datasets/ml11.csv)

Trained pipelines and honest held-out test metrics are saved via joblib/JSON in
app/ml/saved_models/. The Flask web app loads these saved artifacts lazily and
never retrains on startup or per request.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    accuracy_score,
    f1_score,
    mean_absolute_error,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
    root_mean_squared_error,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

BASE_DIR = Path(__file__).resolve().parent.parent.parent
DEFAULT_DATASETS_DIR = BASE_DIR / "datasets"
DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parent / "saved_models"

CROP_NUMERIC_FEATURES = ["N", "P", "K", "temperature", "humidity", "ph", "rainfall"]
CROP_CATEGORICAL_FEATURES = ["soil_type"]

IRRIGATION_NUMERIC_FEATURES = [
    "soil_moisture",
    "expected_moisture",
    "temperature",
    "rainfall",
    "humidity",
    "days_since_last_irrigation",
    "eto_mm_day",
]
IRRIGATION_CATEGORICAL_FEATURES = ["crop", "soil_type"]


def train_crop_model(
    dataset_path: Path | str | None = None,
    output_dir: Path | str | None = None,
) -> dict[str, Any]:
    """Train and evaluate the Crop Recommendation Random Forest classifier."""
    dataset_file = Path(dataset_path) if dataset_path else DEFAULT_DATASETS_DIR / "crops.csv"
    out_dir = Path(output_dir) if output_dir else DEFAULT_OUTPUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    if not dataset_file.exists():
        raise FileNotFoundError(f"Crop dataset not found at {dataset_file}")

    df = pd.read_csv(dataset_file)
    required_cols = CROP_NUMERIC_FEATURES + ["label"]
    missing = [c for c in required_cols if c not in df.columns]
    if missing:
        raise ValueError(f"crops.csv is missing required columns: {missing}")

    # External datasets (e.g. Kaggle Crop Recommendation) may omit soil_type
    if "soil_type" not in df.columns:
        df["soil_type"] = "Loamy"

    df = df.dropna(subset=["label"]).copy()
    df["label"] = df["label"].astype(str).str.strip()
    df["soil_type"] = df["soil_type"].fillna("Loamy").astype(str).str.strip()

    X = df[CROP_NUMERIC_FEATURES + CROP_CATEGORICAL_FEATURES]
    y = df["label"]

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    preprocessor = ColumnTransformer(
        transformers=[
            ("num", SimpleImputer(strategy="median"), CROP_NUMERIC_FEATURES),
            (
                "cat",
                Pipeline(
                    steps=[
                        ("imputer", SimpleImputer(strategy="most_frequent")),
                        ("encoder", OneHotEncoder(handle_unknown="ignore")),
                    ]
                ),
                CROP_CATEGORICAL_FEATURES,
            ),
        ]
    )

    pipeline = Pipeline(
        steps=[
            ("preprocess", preprocessor),
            (
                "classifier",
                RandomForestClassifier(
                    n_estimators=100,
                    max_depth=14,
                    min_samples_split=4,
                    min_samples_leaf=2,
                    random_state=42,
                    n_jobs=-1,
                ),
            ),
        ]
    )

    pipeline.fit(X_train, y_train)
    y_pred = pipeline.predict(X_test)

    metrics = {
        "model_name": "CropRecommendationRandomForest",
        "dataset_path": str(dataset_file.name),
        "total_rows": int(len(df)),
        "train_rows": int(len(X_train)),
        "test_rows": int(len(X_test)),
        "num_classes": int(y.nunique()),
        "classes": sorted(y.unique().tolist()),
        "known_soil_types": sorted(df["soil_type"].unique().tolist()),
        "features": CROP_NUMERIC_FEATURES + CROP_CATEGORICAL_FEATURES,
        "accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
        "macro_f1": round(float(f1_score(y_test, y_pred, average="macro")), 4),
        "weighted_f1": round(float(f1_score(y_test, y_pred, average="weighted")), 4),
        "trained_at": datetime.now(timezone.utc).isoformat(),
    }

    model_path = out_dir / "crop_model.joblib"
    metrics_path = out_dir / "crop_model_metrics.json"
    joblib.dump(pipeline, model_path, compress=3)
    metrics_path.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    return metrics


def train_irrigation_model(
    dataset_path: Path | str | None = None,
    output_dir: Path | str | None = None,
) -> dict[str, Any]:
    """Train and evaluate the Smart Irrigation classifier and water-depth regressor."""
    dataset_file = Path(dataset_path) if dataset_path else DEFAULT_DATASETS_DIR / "ml11.csv"
    out_dir = Path(output_dir) if output_dir else DEFAULT_OUTPUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    if not dataset_file.exists():
        raise FileNotFoundError(f"Irrigation dataset not found at {dataset_file}")

    df = pd.read_csv(dataset_file)
    required_cols = IRRIGATION_NUMERIC_FEATURES + ["crop", "watering_required"]
    missing = [c for c in required_cols if c not in df.columns]
    if missing:
        raise ValueError(f"ml11.csv is missing required columns: {missing}")

    if "soil_type" not in df.columns:
        df["soil_type"] = "Loamy"
    if "recommended_water_mm" not in df.columns:
        df["recommended_water_mm"] = np.where(df["watering_required"] == 1, 8.0, 0.0)

    df = df.dropna(subset=["watering_required"]).copy()
    df["crop"] = df["crop"].fillna("Unknown").astype(str).str.strip()
    df["soil_type"] = df["soil_type"].fillna("Loamy").astype(str).str.strip()
    df["watering_required"] = df["watering_required"].astype(int)

    X = df[IRRIGATION_NUMERIC_FEATURES + IRRIGATION_CATEGORICAL_FEATURES]
    y_cls = df["watering_required"]

    X_train, X_test, y_train, y_test = train_test_split(
        X, y_cls, test_size=0.2, random_state=42, stratify=y_cls
    )

    def build_preprocessor() -> ColumnTransformer:
        return ColumnTransformer(
            transformers=[
                ("num", SimpleImputer(strategy="median"), IRRIGATION_NUMERIC_FEATURES),
                (
                    "cat",
                    Pipeline(
                        steps=[
                            ("imputer", SimpleImputer(strategy="most_frequent")),
                            ("encoder", OneHotEncoder(handle_unknown="ignore")),
                        ]
                    ),
                    IRRIGATION_CATEGORICAL_FEATURES,
                ),
            ]
        )

    classifier_pipeline = Pipeline(
        steps=[
            ("preprocess", build_preprocessor()),
            (
                "classifier",
                RandomForestClassifier(
                    n_estimators=100,
                    max_depth=14,
                    min_samples_split=4,
                    min_samples_leaf=2,
                    random_state=42,
                    n_jobs=-1,
                ),
            ),
        ]
    )
    classifier_pipeline.fit(X_train, y_train)
    y_pred = classifier_pipeline.predict(X_test)
    y_proba = classifier_pipeline.predict_proba(X_test)[:, 1]

    # Train water-depth regressor strictly on rows where irrigation is required
    irr_df = df[df["watering_required"] == 1].copy()
    X_reg = irr_df[IRRIGATION_NUMERIC_FEATURES + IRRIGATION_CATEGORICAL_FEATURES]
    y_reg = irr_df["recommended_water_mm"].astype(float)
    Xr_train, Xr_test, yr_train, yr_test = train_test_split(
        X_reg, y_reg, test_size=0.2, random_state=42
    )

    regressor_pipeline = Pipeline(
        steps=[
            ("preprocess", build_preprocessor()),
            (
                "regressor",
                RandomForestRegressor(
                    n_estimators=100,
                    max_depth=14,
                    min_samples_split=4,
                    min_samples_leaf=2,
                    random_state=42,
                    n_jobs=-1,
                ),
            ),
        ]
    )
    regressor_pipeline.fit(Xr_train, yr_train)
    yr_pred = regressor_pipeline.predict(Xr_test)

    metrics = {
        "model_name": "SmartIrrigationRandomForest",
        "dataset_path": str(dataset_file.name),
        "total_rows": int(len(df)),
        "train_rows": int(len(X_train)),
        "test_rows": int(len(X_test)),
        "known_crops": sorted(df["crop"].unique().tolist()),
        "known_soil_types": sorted(df["soil_type"].unique().tolist()),
        "features": IRRIGATION_NUMERIC_FEATURES + IRRIGATION_CATEGORICAL_FEATURES,
        "classifier": {
            "accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
            "precision": round(float(precision_score(y_test, y_pred, zero_division=0)), 4),
            "recall": round(float(recall_score(y_test, y_pred, zero_division=0)), 4),
            "f1": round(float(f1_score(y_test, y_pred, zero_division=0)), 4),
            "roc_auc": round(float(roc_auc_score(y_test, y_proba)), 4),
        },
        "regressor": {
            "train_rows": int(len(Xr_train)),
            "test_rows": int(len(Xr_test)),
            "mae_mm": round(float(mean_absolute_error(yr_test, yr_pred)), 4),
            "rmse_mm": round(float(root_mean_squared_error(yr_test, yr_pred)), 4),
            "r2": round(float(r2_score(yr_test, yr_pred)), 4),
        },
        "trained_at": datetime.now(timezone.utc).isoformat(),
    }

    joblib.dump(classifier_pipeline, out_dir / "irrigation_model.joblib", compress=3)
    joblib.dump(regressor_pipeline, out_dir / "irrigation_volume_model.joblib", compress=3)
    (out_dir / "irrigation_model_metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    return metrics


def train_all_models(
    datasets_dir: Path | str | None = None,
    output_dir: Path | str | None = None,
) -> dict[str, dict[str, Any]]:
    ds_dir = Path(datasets_dir) if datasets_dir else DEFAULT_DATASETS_DIR
    out_dir = Path(output_dir) if output_dir else DEFAULT_OUTPUT_DIR
    crop_metrics = train_crop_model(ds_dir / "crops.csv", out_dir)
    irrigation_metrics = train_irrigation_model(ds_dir / "ml11.csv", out_dir)
    return {"crop_model": crop_metrics, "irrigation_model": irrigation_metrics}
