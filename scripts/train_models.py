"""CLI script to train and evaluate Soil Whisperer ML models offline."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.ml.model_training import train_all_models  # noqa: E402


def main() -> None:
    print("Training Soil Whisperer ML models from datasets/...")
    results = train_all_models()
    print("\n=== Crop Recommendation Model Metrics ===")
    crop = results["crop_model"]
    print(f"Rows: {crop['total_rows']} (train={crop['train_rows']}, test={crop['test_rows']}), Classes: {crop['num_classes']}")
    print(f"Accuracy: {crop['accuracy']:.4f} | Macro F1: {crop['macro_f1']:.4f} | Weighted F1: {crop['weighted_f1']:.4f}")

    print("\n=== Smart Irrigation Model Metrics ===")
    irr = results["irrigation_model"]
    print(f"Rows: {irr['total_rows']} (train={irr['train_rows']}, test={irr['test_rows']}), Crops: {len(irr['known_crops'])}")
    print("Classifier:", json.dumps(irr["classifier"]))
    print("Regressor :", json.dumps(irr["regressor"]))
    print("\nSaved artifacts to app/ml/saved_models/")


if __name__ == "__main__":
    main()
