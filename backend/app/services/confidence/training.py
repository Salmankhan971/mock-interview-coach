"""Reproducible, subject-independent training and evaluation pipeline for posture & engagement models."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

import numpy as np


MULTIPOSTURE_UPPER_LABEL_MAP: dict[str, str] = {
    "TUP": "upright_sitting",
    "TLF": "forward_leaning",
    "TLB": "excessive_backward_leaning",
    "TLR": "shoulder_imbalance",
    "TLL": "shoulder_imbalance",
}


@dataclass
class EvaluationReport:
    model_name: str
    labels: list[str]
    precision_macro: float
    recall_macro: float
    f1_macro: float
    precision_weighted: float
    recall_weighted: float
    f1_weighted: float
    confusion_matrix: list[list[int]]
    per_class: dict[str, dict[str, float]]


def subject_independent_split(
    indices: Sequence[int],
    subjects: Sequence[str],
    *,
    test_size: float = 0.2,
    seed: int = 42,
) -> tuple[list[int], list[int]]:
    """Split row indices strictly by subject ID so zero subject data leaks between train and test."""
    if len(indices) != len(subjects):
        raise ValueError("indices and subjects must have identical length.")
    unique_subjects = sorted(set(subjects))
    if len(unique_subjects) < 2:
        raise ValueError("At least 2 distinct subjects are required for subject-independent splitting.")

    rng = np.random.default_rng(seed)
    shuffled = list(unique_subjects)
    rng.shuffle(shuffled)

    n_test_subj = max(1, min(len(unique_subjects) - 1, int(round(len(unique_subjects) * test_size))))
    test_subjects = set(shuffled[:n_test_subj])

    train_idx = [idx for idx, subj in zip(indices, subjects) if subj not in test_subjects]
    test_idx = [idx for idx, subj in zip(indices, subjects) if subj in test_subjects]
    return train_idx, test_idx


def make_group_kfold_splits(
    indices: Sequence[int],
    subjects: Sequence[str],
    *,
    n_splits: int = 5,
) -> list[tuple[list[int], list[int]]]:
    """Create subject-disjoint K-fold splits on the training partition only."""
    unique_subjects = sorted(set(subjects))
    k = min(n_splits, len(unique_subjects))
    if k < 2:
        raise ValueError("At least 2 subjects needed for group K-fold validation.")

    folds: list[set[str]] = [set() for _ in range(k)]
    for i, subj in enumerate(unique_subjects):
        folds[i % k].add(subj)

    splits: list[tuple[list[int], list[int]]] = []
    for val_subjects in folds:
        tr = [idx for idx, s in zip(indices, subjects) if s not in val_subjects]
        va = [idx for idx, s in zip(indices, subjects) if s in val_subjects]
        splits.append((tr, va))
    return splits


def compute_classification_metrics(
    y_true: Sequence[str],
    y_pred: Sequence[str],
    model_name: str = "model",
) -> EvaluationReport:
    """Compute macro/weighted Precision, Recall, F1-score, and confusion matrix without data leakage."""
    if len(y_true) != len(y_pred):
        raise ValueError("y_true and y_pred must have equal length.")
    labels = sorted(set(y_true) | set(y_pred))
    label_to_i = {lbl: i for i, lbl in enumerate(labels)}
    n = len(labels)
    cm = [[0 for _ in range(n)] for _ in range(n)]
    for t, p in zip(y_true, y_pred):
        cm[label_to_i[t]][label_to_i[p]] += 1

    per_class: dict[str, dict[str, float]] = {}
    supports: list[int] = []
    precisions: list[float] = []
    recalls: list[float] = []
    f1s: list[float] = []

    for i, lbl in enumerate(labels):
        tp = cm[i][i]
        fp = sum(cm[r][i] for r in range(n) if r != i)
        fn = sum(cm[i][c] for c in range(n) if c != i)
        support = tp + fn

        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0

        supports.append(support)
        precisions.append(prec)
        recalls.append(rec)
        f1s.append(f1)
        per_class[lbl] = {
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1": round(f1, 4),
            "support": float(support),
        }

    total_sup = max(1, sum(supports))
    return EvaluationReport(
        model_name=model_name,
        labels=labels,
        precision_macro=round(float(np.mean(precisions)) if precisions else 0.0, 4),
        recall_macro=round(float(np.mean(recalls)) if recalls else 0.0, 4),
        f1_macro=round(float(np.mean(f1s)) if f1s else 0.0, 4),
        precision_weighted=round(sum(p * s for p, s in zip(precisions, supports)) / total_sup, 4),
        recall_weighted=round(sum(r * s for r, s in zip(recalls, supports)) / total_sup, 4),
        f1_weighted=round(sum(f * s for f, s in zip(f1s, supports)) / total_sup, 4),
        confusion_matrix=cm,
        per_class=per_class,
    )


def load_tabular_dataset(
    csv_path: Path,
    *,
    dataset_type: str,
    subject_col: str = "subject_id",
    label_col: str = "label",
) -> tuple[np.ndarray, list[str], list[str], list[str]]:
    """Load CSV features, mapped labels, and subject IDs without touching external raw images."""
    if not csv_path.exists():
        raise FileNotFoundError(f"Dataset CSV not found: {csv_path}")

    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
    if not rows:
        raise ValueError(f"Dataset CSV is empty: {csv_path}")

    fieldnames = list(rows[0].keys())
    if label_col not in fieldnames:
        raise ValueError(f"Label column '{label_col}' not found in {csv_path}. Available: {fieldnames}")
    if subject_col not in fieldnames:
        raise ValueError(
            f"Subject column '{subject_col}' missing in {csv_path}; subject-independent split requires a subject identifier."
        )

    excluded = {subject_col, label_col, "lower_label", "timestamp", "frame_id"}
    feature_cols = [c for c in fieldnames if c not in excluded]

    X_rows: list[list[float]] = []
    y_labels: list[str] = []
    subjects: list[str] = []

    for r in rows:
        raw_lbl = str(r[label_col]).strip()
        if dataset_type == "multiposture":
            mapped = MULTIPOSTURE_UPPER_LABEL_MAP.get(raw_lbl)
            if mapped is None:
                continue
            y_labels.append(mapped)
        else:
            y_labels.append(raw_lbl)
        subjects.append(str(r[subject_col]).strip())
        X_rows.append([float(r[c]) if r[c] not in ("", None, "NaN", "nan") else 0.0 for c in feature_cols])

    return np.asarray(X_rows, dtype=np.float32), y_labels, subjects, feature_cols


def train_and_compare_models(
    X: np.ndarray,
    y: Sequence[str],
    subjects: Sequence[str],
    *,
    feature_names: Sequence[str],
    test_size: float = 0.2,
    seed: int = 42,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    """Compare Random Forest and XGBoost with strict subject-independent CV + holdout test."""
    try:
        import joblib
        from sklearn.calibration import CalibratedClassifierCV
        from sklearn.ensemble import RandomForestClassifier
        from sklearn.preprocessing import LabelEncoder
    except ImportError as exc:
        raise RuntimeError(
            "ML training dependencies are not installed. Install backend/requirements-ml.txt "
            "(scikit-learn, xgboost, joblib) before running model training."
        ) from exc

    all_indices = list(range(len(y)))
    train_idx, test_idx = subject_independent_split(all_indices, subjects, test_size=test_size, seed=seed)

    X_train_full = X[train_idx]
    y_train_full = [y[i] for i in train_idx]
    subj_train = [subjects[i] for i in train_idx]

    X_test = X[test_idx]
    y_test = [y[i] for i in test_idx]

    le = LabelEncoder()
    y_train_enc = le.fit_transform(y_train_full)

    # Subject-independent CV ONLY on training split (never touches X_test / y_test)
    cv_splits = make_group_kfold_splits(list(range(len(train_idx))), subj_train, n_splits=5)

    candidates: dict[str, Any] = {
        "random_forest": lambda: RandomForestClassifier(
            n_estimators=200,
            max_depth=10,
            class_weight="balanced",
            random_state=seed,
            n_jobs=-1,
        ),
    }

    try:
        from xgboost import XGBClassifier

        candidates["xgboost"] = lambda: XGBClassifier(
            n_estimators=200,
            max_depth=5,
            learning_rate=0.05,
            subsample=0.85,
            colsample_bytree=0.85,
            random_state=seed,
            eval_metric="mlogloss",
        )
    except ImportError:
        pass

    cv_results: dict[str, dict[str, Any]] = {}
    best_name = ""
    best_f1 = -1.0

    for name, builder in candidates.items():
        oof_true: list[str] = []
        oof_pred: list[str] = []
        for tr_i, va_i in cv_splits:
            clf = builder()
            clf.fit(X_train_full[tr_i], y_train_enc[tr_i])
            preds_enc = clf.predict(X_train_full[va_i])
            oof_true.extend(y_train_full[j] for j in va_i)
            oof_pred.extend(str(lbl) for lbl in le.inverse_transform(preds_enc))

        rep = compute_classification_metrics(oof_true, oof_pred, model_name=name)
        cv_results[name] = {
            "precision_macro": rep.precision_macro,
            "recall_macro": rep.recall_macro,
            "f1_macro": rep.f1_macro,
            "f1_weighted": rep.f1_weighted,
            "confusion_matrix": rep.confusion_matrix,
            "labels": rep.labels,
        }
        if rep.f1_macro > best_f1:
            best_f1 = rep.f1_macro
            best_name = name

    # Fit winning model + probability calibration on training split only, then evaluate once on held-out test subjects
    base_clf = candidates[best_name]()
    calibrated = CalibratedClassifierCV(base_clf, method="isotonic", cv=3)
    calibrated.fit(X_train_full, y_train_enc)
    test_preds_enc = calibrated.predict(X_test)
    test_preds = [str(lbl) for lbl in le.inverse_transform(test_preds_enc)]
    test_report = compute_classification_metrics(y_test, test_preds, model_name=f"{best_name}_calibrated")

    artifact_path = None
    if output_dir is not None:
        output_dir.mkdir(parents=True, exist_ok=True)
        artifact_path = output_dir / f"{best_name}_calibrated.joblib"
        joblib.dump(
            {
                "model": calibrated,
                "label_encoder": le,
                "feature_names": list(feature_names),
                "model_version": f"{best_name}-calibrated-v1.0.0",
                "train_subjects": sorted(set(subj_train)),
                "test_subjects": sorted(set(subjects[i] for i in test_idx)),
            },
            artifact_path,
        )
        from app.services.confidence.confidence_predictor import compute_file_sha256

        sidecar_path = Path(str(artifact_path) + ".sha256")
        sidecar_path.write_text(compute_file_sha256(artifact_path) + "\n", encoding="utf-8")

    return {
        "selected_model": best_name,
        "train_samples": len(train_idx),
        "test_samples": len(test_idx),
        "train_subjects_count": len(set(subj_train)),
        "test_subjects_count": len(set(subjects[i] for i in test_idx)),
        "cv_comparison": cv_results,
        "holdout_test_metrics": {
            "precision_macro": test_report.precision_macro,
            "recall_macro": test_report.recall_macro,
            "f1_macro": test_report.f1_macro,
            "precision_weighted": test_report.precision_weighted,
            "recall_weighted": test_report.recall_weighted,
            "f1_weighted": test_report.f1_weighted,
            "confusion_matrix": test_report.confusion_matrix,
            "labels": test_report.labels,
            "per_class": test_report.per_class,
        },
        "artifact_path": str(artifact_path) if artifact_path else None,
    }
