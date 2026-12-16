"""CLI script for reproducible, subject-independent posture & engagement model training."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.services.confidence.training import load_tabular_dataset, train_and_compare_models


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Train and compare Random Forest vs XGBoost using subject-independent validation."
    )
    parser.add_argument("--dataset-type", choices=["multiposture", "confidetect", "custom_csv"], required=True)
    parser.add_argument("--csv-path", type=Path, required=True)
    parser.add_argument("--subject-col", default="subject_id")
    parser.add_argument("--label-col", default="label")
    parser.add_argument("--test-size", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output-dir", type=Path, default=BACKEND_ROOT / "data" / "models")
    args = parser.parse_args()

    X, y, subjects, feature_names = load_tabular_dataset(
        args.csv_path,
        dataset_type=args.dataset_type,
        subject_col=args.subject_col,
        label_col=args.label_col,
    )
    results = train_and_compare_models(
        X,
        y,
        subjects,
        feature_names=feature_names,
        test_size=args.test_size,
        seed=args.seed,
        output_dir=args.output_dir,
    )
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
