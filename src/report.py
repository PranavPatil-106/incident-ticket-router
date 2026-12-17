"""Evaluation summaries built from each model's saved cross-validation results."""
import io
import json
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support

from src.train import candidate_path

THRESHOLDS = [round(step * 0.05, 2) for step in range(20)]


def load_evaluation(model_name: str) -> tuple[dict[str, Any], pd.DataFrame]:
    metrics_path = candidate_path(model_name, "_metrics.json")
    if not metrics_path.is_file():
        raise FileNotFoundError("No evaluation found. Train the models first.")
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    predictions = pd.read_csv(
        candidate_path(model_name, "_cv_predictions.csv"), keep_default_na=False
    )
    return metrics, predictions


def threshold_table(predictions: pd.DataFrame) -> list[dict[str, Any]]:
    rows = []
    for threshold in THRESHOLDS:
        # OTHER is a bucket of small teams, not a queue a ticket can be sent to.
        routed = predictions[
            (predictions["confidence"] >= threshold)
            & predictions["predicted_group"].ne("OTHER")
        ]
        rows.append(
            {
                "threshold": threshold,
                "coverage": len(routed) / len(predictions),
                "accuracy": float(routed["correct"].mean()) if len(routed) else None,
                "needs_review": len(predictions) - len(routed),
            }
        )
    return rows


def _keywords(limit: int = 8) -> dict[str, list[str]]:
    """Strongest TF-IDF terms per team, from the Logistic Regression model."""
    model = joblib.load(candidate_path("Logistic Regression"))
    classifier = model.named_steps["classifier"]
    if len(classifier.classes_) < 3:  # binary models store a single row
        return {}
    terms = model.named_steps["tfidf"].get_feature_names_out()
    return {
        str(group): [str(term) for term in terms[np.argsort(-row)[:limit]]]
        for group, row in zip(classifier.classes_, classifier.coef_)
    }


def build_report(model_name: str) -> dict[str, Any]:
    metrics, predictions = load_evaluation(model_name)
    groups = metrics["groups"]
    true, predicted = predictions["true_group"], predictions["predicted_group"]
    scores = precision_recall_fscore_support(
        true, predicted, labels=groups, zero_division=0
    )
    errors = predictions.loc[
        ~predictions["correct"],
        ["incident_number", "description", "true_group", "predicted_group", "confidence"],
    ].sort_values("confidence", ascending=False)
    return {
        "model": model_name,
        "rows": metrics["row_count"],
        "trained": metrics["training_date"],
        "min_group_size": metrics["min_group_size"],
        "accuracy": float(predictions["correct"].mean()),
        "macro_f1": float(np.mean(scores[2])),
        "baseline_accuracy": float(true.value_counts(normalize=True).iloc[0]),
        "original_group_accuracy": metrics["original_group_accuracy"],
        "groups": groups,
        "per_group": [
            {
                "group": group,
                "precision": float(precision),
                "recall": float(recall),
                "f1": float(f1),
                "tickets": int(support),
            }
            for group, precision, recall, f1, support in zip(groups, *scores)
        ],
        "confusion": confusion_matrix(true, predicted, labels=groups).tolist(),
        "thresholds": threshold_table(predictions),
        "errors": errors.to_dict("records"),
        "merged_groups": {
            group: metrics["group_counts_before_merge"][group]
            for group in metrics["merged_groups"]
        },
        "keywords": _keywords(),
    }


def excel_report(model_name: str) -> bytes:
    report = build_report(model_name)
    summary = [
        {"metric": key, "value": report[key]}
        for key in ("model", "accuracy", "macro_f1", "rows", "trained")
    ]
    confusion = pd.DataFrame(
        report["confusion"], index=report["groups"], columns=report["groups"]
    ).rename_axis("true_group")
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        for name, rows in (
            ("Summary", summary),
            ("Per-group", report["per_group"]),
            ("Misclassified", report["errors"]),
            ("Thresholds", report["thresholds"]),
        ):
            pd.DataFrame(rows).to_excel(writer, sheet_name=name, index=False)
        confusion.to_excel(writer, sheet_name="Confusion matrix")
        # Ticket text starting with "=" must stay text, not become a formula.
        for sheet in writer.book.worksheets:
            for row in sheet.iter_rows():
                for cell in row:
                    if cell.data_type == "f":
                        cell.data_type = "s"
    return output.getvalue()
