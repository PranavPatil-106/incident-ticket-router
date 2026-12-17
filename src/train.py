import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_recall_fscore_support,
)
from sklearn.model_selection import (
    StratifiedKFold,
    cross_val_predict,
    cross_val_score,
    train_test_split,
)
from sklearn.naive_bayes import ComplementNB
from sklearn.pipeline import Pipeline
from sklearn.svm import LinearSVC

from src.clean import load_data
from src.config import (
    CONFIDENCE_THRESHOLD,
    DATA_DIR,
    MIN_GROUP_SIZE,
    MODEL_PATH,
    RANDOM_STATE,
    TEST_SIZE,
)

MODEL_NAMES = ("Logistic Regression", "Calibrated LinearSVC", "Complement Naive Bayes")


def create_pipeline(model_name: str = "Logistic Regression") -> Pipeline:
    if model_name == "Logistic Regression":
        classifier = LogisticRegression(
            class_weight="balanced",
            max_iter=1000,
            random_state=RANDOM_STATE,
        )
    elif model_name == "Calibrated LinearSVC":
        classifier = CalibratedClassifierCV(
            estimator=LinearSVC(class_weight="balanced", random_state=RANDOM_STATE),
            cv=3,
        )
    elif model_name == "Complement Naive Bayes":
        classifier = ComplementNB()
    else:
        raise ValueError(f"Unknown model: {model_name}")

    return Pipeline(
        [
            (
                "tfidf",
                TfidfVectorizer(
                    ngram_range=(1, 2),
                    min_df=2,
                    sublinear_tf=True,
                ),
            ),
            ("classifier", classifier),
        ]
    )


def _prediction_frame(
    data: pd.DataFrame,
    indices: np.ndarray,
    predicted: list[str],
    probabilities: np.ndarray,
) -> pd.DataFrame:
    rows = data.iloc[indices]
    confidences = probabilities.max(axis=1)
    result = pd.DataFrame(
        {
            "incident_number": rows["incident_number"].to_numpy(),
            "description": rows["description"].to_numpy(),
            "true_group": rows["final_group"].to_numpy(),
            "predicted_group": predicted,
            "confidence": confidences,
        }
    )
    result["correct"] = result["true_group"].eq(result["predicted_group"])
    result["needs_human"] = result["confidence"] < CONFIDENCE_THRESHOLD
    return result


def _evaluate_model(
    model_name: str,
    data: pd.DataFrame,
    train_indices: np.ndarray,
    test_indices: np.ndarray,
    folds: StratifiedKFold,
    model_dir: Path,
    min_group_size: int,
    group_counts_before_merge: dict[str, int],
    merged_groups: list[str],
) -> tuple[dict[str, Any], Pipeline]:
    texts = data["description"].tolist()
    labels = data["final_group"].to_numpy()
    groups = sorted(data["final_group"].unique().tolist())
    model = create_pipeline(model_name)
    model.fit([texts[index] for index in train_indices], labels[train_indices])
    test_probabilities = model.predict_proba([texts[index] for index in test_indices])
    test_predictions = model.named_steps["classifier"].classes_
    test_labels = [str(test_predictions[index]) for index in test_probabilities.argmax(axis=1)]
    test_frame = _prediction_frame(data, test_indices, test_labels, test_probabilities)

    cv_probabilities = cross_val_predict(
        create_pipeline(model_name),
        texts,
        labels,
        cv=folds,
        method="predict_proba",
    )
    cv_labels = [groups[index] for index in cv_probabilities.argmax(axis=1)]
    cv_scores = cross_val_score(
        create_pipeline(model_name),
        texts,
        labels,
        cv=folds,
        scoring="f1_macro",
    )
    cv_frame = _prediction_frame(
        data,
        np.arange(len(data)),
        cv_labels,
        cv_probabilities,
    )
    report = classification_report(
        test_frame["true_group"],
        test_frame["predicted_group"],
        labels=groups,
        output_dict=True,
        zero_division=0,
    )
    precision, recall, group_f1, support = precision_recall_fscore_support(
        test_frame["true_group"],
        test_frame["predicted_group"],
        labels=groups,
        average=None,
        zero_division=0,
    )
    metrics: dict[str, Any] = {
        "model_name": model_name,
        "row_count": len(data),
        "train_rows": len(train_indices),
        "test_rows": len(test_indices),
        "groups": groups,
        "group_counts": {
            str(key): int(value)
            for key, value in data["final_group"].value_counts().items()
        },
        "group_counts_before_merge": group_counts_before_merge,
        "merged_groups": merged_groups,
        "min_group_size": min_group_size,
        "original_group_available": "original_group" in data.columns,
        "original_group_accuracy": (
            float(
                data.iloc[test_indices]["original_group"]
                .eq(data.iloc[test_indices]["final_group"])
                .mean()
            )
            if "original_group" in data.columns
            else None
        ),
        "training_date": datetime.now().astimezone().isoformat(timespec="seconds"),
        "baseline_group": str(data.iloc[train_indices]["final_group"].value_counts().idxmax()),
        "accuracy": float(accuracy_score(test_frame["true_group"], test_frame["predicted_group"])),
        "macro_f1": float(f1_score(test_frame["true_group"], test_frame["predicted_group"], average="macro", zero_division=0)),
        "weighted_f1": float(f1_score(test_frame["true_group"], test_frame["predicted_group"], average="weighted", zero_division=0)),
        "cv_mean_macro_f1": float(np.mean(cv_scores)),
        "cv_std_macro_f1": float(np.std(cv_scores)),
        "cv_macro_f1_scores": [float(score) for score in cv_scores],
        "classification_report": report,
        "per_group": {
            group: {
                "precision": float(precision[index]),
                "recall": float(recall[index]),
                "f1": float(group_f1[index]),
                "support": int(support[index]),
            }
            for index, group in enumerate(groups)
        },
        "confusion_matrix": confusion_matrix(
            test_frame["true_group"], test_frame["predicted_group"], labels=groups
        ).tolist(),
        "confusion_matrix_labels": groups,
    }

    slug = model_name.lower().replace(" ", "_")
    candidate_dir = model_dir / "candidates"
    candidate_dir.mkdir(parents=True, exist_ok=True)
    model.fit(texts, labels)
    joblib.dump(model, candidate_dir / f"{slug}.joblib")
    with (candidate_dir / f"{slug}_metrics.json").open("w", encoding="utf-8") as file:
        json.dump(metrics, file, indent=2)
    test_frame.to_csv(candidate_dir / f"{slug}_test_predictions.csv", index=False)
    cv_frame.to_csv(candidate_dir / f"{slug}_cv_predictions.csv", index=False)
    return metrics, model


def _save_active_artifacts(
    model: Pipeline,
    metrics: dict[str, Any],
    model_dir: Path,
    test_predictions_path: Path,
    cv_predictions_path: Path,
    test_frame: pd.DataFrame,
    cv_frame: pd.DataFrame,
) -> None:
    model_dir.mkdir(parents=True, exist_ok=True)
    model_path = model_dir / "model.joblib"
    joblib.dump(model, model_path)
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    version_path = model_dir / f"model_{stamp}.joblib"
    suffix = 2
    while version_path.exists():
        version_path = model_dir / f"model_{stamp}_{suffix}.joblib"
        suffix += 1
    shutil.copy2(model_path, version_path)
    metrics_path = model_dir / "metrics.json"
    with metrics_path.open("w", encoding="utf-8") as file:
        json.dump(metrics, file, indent=2)
    test_frame.to_csv(test_predictions_path, index=False)
    cv_frame.to_csv(cv_predictions_path, index=False)


def train(
    data_dir: Path = DATA_DIR,
    model_path: Path = MODEL_PATH,
    min_group_size: int = MIN_GROUP_SIZE,
) -> dict[str, Any]:
    """Train, compare, and persist models and evaluation predictions."""
    data = load_data(data_dir=data_dir, min_group_size=min_group_size)
    if data.empty:
        raise ValueError("No usable incidents remain after cleaning.")
    counts = data["final_group"].value_counts()
    if counts.size < 2:
        raise ValueError("Training requires at least two assignment groups.")
    if int(counts.min()) < 5:
        raise ValueError(
            "Each assignment group must have at least 5 incidents for "
            "stratified 5-fold cross-validation."
        )

    labels = data["final_group"].to_numpy()
    indices = np.arange(len(data))
    train_indices, test_indices = train_test_split(
        indices,
        test_size=TEST_SIZE,
        random_state=RANDOM_STATE,
        stratify=labels,
    )
    folds = StratifiedKFold(n_splits=5, shuffle=True, random_state=RANDOM_STATE)
    model_dir = model_path.parent
    before_merge = data.attrs.get("group_counts_before_merge", {})
    merged_groups = data.attrs.get("merged_groups", [])
    comparison: dict[str, Any] = {"models": [], "active_model": "Logistic Regression"}
    evaluated: dict[str, tuple[dict[str, Any], Pipeline]] = {}

    for model_name in MODEL_NAMES:
        metrics, fitted_model = _evaluate_model(
            model_name,
            data,
            train_indices,
            test_indices,
            folds,
            model_dir,
            min_group_size,
            before_merge,
            merged_groups,
        )
        evaluated[model_name] = (metrics, fitted_model)
        comparison["models"].append(
            {
                "model": model_name,
                "accuracy": metrics["accuracy"],
                "macro_f1": metrics["macro_f1"],
                "weighted_f1": metrics["weighted_f1"],
                "cv_mean_macro_f1": metrics["cv_mean_macro_f1"],
                "cv_std_macro_f1": metrics["cv_std_macro_f1"],
            }
        )

    comparison_path = model_dir / "comparison.json"
    model_dir.mkdir(parents=True, exist_ok=True)
    with comparison_path.open("w", encoding="utf-8") as file:
        json.dump(comparison, file, indent=2)

    metrics, model = evaluated["Logistic Regression"]
    slug = "logistic_regression"
    _save_active_artifacts(
        model,
        metrics,
        model_dir,
        model_dir / "test_predictions.csv",
        model_dir / "cv_predictions.csv",
        pd.read_csv(model_dir / "candidates" / f"{slug}_test_predictions.csv"),
        pd.read_csv(model_dir / "candidates" / f"{slug}_cv_predictions.csv"),
    )
    _append_history(model_dir, metrics)
    return metrics


def _append_history(model_dir: Path, metrics: dict[str, Any]) -> None:
    path = model_dir / "history.csv"
    entry = pd.DataFrame(
        [
            {
                "date": metrics["training_date"],
                "rows": metrics["row_count"],
                "accuracy": metrics["accuracy"],
                "macro_f1": metrics["macro_f1"],
            }
        ]
    )
    entry.to_csv(path, mode="a", header=not path.exists(), index=False)


def select_model(model_name: str, model_path: Path = MODEL_PATH) -> dict[str, Any]:
    """Promote one evaluated comparison candidate to the active model."""
    if model_name not in MODEL_NAMES:
        raise ValueError(f"Unknown model: {model_name}")
    model_dir = model_path.parent
    slug = model_name.lower().replace(" ", "_")
    candidate_dir = model_dir / "candidates"
    candidate_model = candidate_dir / f"{slug}.joblib"
    if not candidate_model.is_file():
        raise FileNotFoundError("Run model training and comparison before selecting a model.")

    model = joblib.load(candidate_model)
    with (candidate_dir / f"{slug}_metrics.json").open(encoding="utf-8") as file:
        metrics = json.load(file)
    metrics["training_date"] = datetime.now().astimezone().isoformat(timespec="seconds")
    metrics["model_name"] = model_name
    _save_active_artifacts(
        model,
        metrics,
        model_dir,
        model_dir / "test_predictions.csv",
        model_dir / "cv_predictions.csv",
        pd.read_csv(candidate_dir / f"{slug}_test_predictions.csv"),
        pd.read_csv(candidate_dir / f"{slug}_cv_predictions.csv"),
    )

    comparison_path = model_dir / "comparison.json"
    with comparison_path.open(encoding="utf-8") as file:
        comparison = json.load(file)
    comparison["active_model"] = model_name
    with comparison_path.open("w", encoding="utf-8") as file:
        json.dump(comparison, file, indent=2)
    _append_history(model_dir, metrics)
    return metrics
