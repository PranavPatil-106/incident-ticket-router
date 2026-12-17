import io
import json
from pathlib import Path
from typing import Any

import joblib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import streamlit as st

from src.config import MODEL_PATH
from src.train import select_model

THRESHOLDS = (0.4, 0.5, 0.6, 0.7, 0.8, 0.9)


@st.cache_data
def load_report_data(model_dir: Path) -> dict[str, Any]:
    metrics_path = model_dir / "metrics.json"
    test_path = model_dir / "test_predictions.csv"
    cv_path = model_dir / "cv_predictions.csv"
    if not metrics_path.exists() or not test_path.exists() or not cv_path.exists():
        raise FileNotFoundError("No saved evaluation report found. Train a model first.")
    with metrics_path.open(encoding="utf-8") as file:
        metrics = json.load(file)
    test_predictions = pd.read_csv(test_path)
    cv_predictions = pd.read_csv(cv_path)

    comparison_path = model_dir / "comparison.json"
    comparison = {}
    if comparison_path.exists():
        with comparison_path.open(encoding="utf-8") as file:
            comparison = json.load(file)
    history_path = model_dir / "history.csv"
    history = pd.read_csv(history_path) if history_path.exists() else pd.DataFrame()
    return {
        "metrics": metrics,
        "test": test_predictions,
        "cv": cv_predictions,
        "comparison": comparison,
        "history": history,
    }


@st.cache_resource
def _load_keyword_model(model_dir: Path) -> Any:
    logistic = model_dir / "candidates" / "logistic_regression.joblib"
    model_path = logistic if logistic.exists() else model_dir / "model.joblib"
    return joblib.load(model_path)


def _threshold_table(
    predictions: pd.DataFrame,
    selected_threshold: float,
) -> pd.DataFrame:
    threshold_values = list(THRESHOLDS)
    if not any(np.isclose(selected_threshold, value) for value in threshold_values):
        threshold_values.append(selected_threshold)
        threshold_values.sort()
    rows = []
    for threshold in threshold_values:
        suggested = predictions[predictions["confidence"] >= threshold]
        rows.append(
            {
                "threshold": threshold,
                "coverage": len(suggested) / len(predictions) if len(predictions) else 0,
                "accuracy": float(suggested["correct"].mean()) if len(suggested) else 0,
                "sent_to_human": len(predictions) - len(suggested),
            }
        )
    return pd.DataFrame(rows)


def _excel_report(
    metrics: dict[str, Any],
    predictions: pd.DataFrame,
    thresholds: pd.DataFrame,
) -> bytes:
    per_group = pd.DataFrame(metrics["per_group"]).transpose().rename_axis("group")
    confusion = pd.DataFrame(
        metrics["confusion_matrix"],
        index=metrics["confusion_matrix_labels"],
        columns=metrics["confusion_matrix_labels"],
    ).rename_axis("true_group")
    misclassified = predictions.loc[~predictions["correct"]]
    summary = pd.DataFrame(
        [
            {"metric": name, "value": metrics.get(name)}
            for name in (
                "accuracy",
                "macro_f1",
                "weighted_f1",
                "row_count",
                "train_rows",
                "test_rows",
                "training_date",
            )
        ]
    )
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        summary.to_excel(writer, sheet_name="Summary", index=False)
        per_group.to_excel(writer, sheet_name="Per-group")
        confusion.to_excel(writer, sheet_name="Confusion matrix")
        misclassified.to_excel(writer, sheet_name="Misclassified", index=False)
        thresholds.to_excel(writer, sheet_name="Thresholds", index=False)
    return output.getvalue()


def render_report(
    confidence_threshold: float,
    model_dir: Path = MODEL_PATH.parent,
) -> None:
    try:
        report = load_report_data(model_dir)
    except (FileNotFoundError, OSError, ValueError, json.JSONDecodeError) as error:
        st.info(str(error))
        return

    metrics = report["metrics"]
    predictions = report["test"].copy()
    st.subheader("Model Report")
    cards = st.columns(6)
    cards[0].metric("Accuracy", f"{metrics['accuracy']:.1%}")
    cards[1].metric("Macro F1", f"{metrics['macro_f1']:.3f}")
    cards[2].metric("Weighted F1", f"{metrics['weighted_f1']:.3f}")
    cards[3].metric("Rows used", f"{metrics['row_count']:,}")
    cards[4].metric("Groups", len(metrics["groups"]))
    cards[5].metric("Training date", str(metrics["training_date"])[:10])

    st.markdown("### Baseline comparison")
    group_counts = metrics.get("group_counts", {})
    baseline_group = metrics.get("baseline_group") or max(group_counts, key=group_counts.get)
    baseline_accuracy = (
        float(predictions["true_group"].eq(baseline_group).mean())
        if len(predictions)
        else 0
    )
    baseline_col, model_col = st.columns(2)
    baseline_col.metric(f"Always predict {baseline_group}", f"{baseline_accuracy:.1%}")
    model_col.metric("Model accuracy", f"{metrics['accuracy']:.1%}")

    st.markdown("### Model comparison")
    comparison = report["comparison"].get("models", [])
    if comparison:
        st.dataframe(pd.DataFrame(comparison), hide_index=True, width="stretch")
        st.caption(f"Active model: {report['comparison'].get('active_model', metrics.get('model_name', 'Logistic Regression'))}")
        button_cols = st.columns(len(comparison))
        for index, row in enumerate(comparison):
            name = row["model"]
            if button_cols[index].button(f"Use {name}", key=f"use-model-{index}"):
                try:
                    select_model(name, model_dir / "model.joblib")
                    load_report_data.clear()
                    _load_keyword_model.clear()
                    st.success(f"{name} is now the active model.")
                    st.rerun()
                except (FileNotFoundError, ValueError, OSError) as error:
                    st.error(str(error))

    st.markdown("### Per-group performance")
    per_group = pd.DataFrame(metrics["per_group"]).transpose()
    per_group.index.name = "group"
    per_group = per_group.reset_index()

    def color_f1(values: pd.Series) -> list[str]:
        return [
            "background-color: #f8d7da" if value < 0.4 else
            "background-color: #ffe5b4" if value <= 0.7 else
            "background-color: #d4edda"
            for value in values
        ]

    st.dataframe(
        per_group.style.apply(color_f1, subset=["f1"]),
        hide_index=True,
        width="stretch",
    )
    st.bar_chart(per_group.set_index("group")[["f1"]])

    st.markdown("### Confusion matrix")
    matrix = pd.crosstab(
        predictions["true_group"],
        predictions["predicted_group"],
        dropna=False,
    ).reindex(
        index=metrics["groups"], columns=metrics["groups"], fill_value=0
    )
    percentages = st.toggle("Show row percentages", value=False)
    plotted_matrix = matrix.div(matrix.sum(axis=1).replace(0, 1), axis=0) * 100 if percentages else matrix
    figure, axis = plt.subplots(figsize=(max(8, len(matrix) * 0.65), 6))
    image = axis.imshow(plotted_matrix, cmap="Blues", aspect="auto")
    figure.colorbar(image, ax=axis, label="Percent" if percentages else "Tickets")
    axis.set_xticks(range(len(matrix.columns)), labels=matrix.columns)
    axis.set_yticks(range(len(matrix.index)), labels=matrix.index)
    axis.set_xlabel("Predicted group")
    axis.set_ylabel("True group")
    plt.setp(axis.get_xticklabels(), rotation=45, ha="right")
    for row in range(len(matrix.index)):
        for column in range(len(matrix.columns)):
            value = plotted_matrix.iloc[row, column]
            axis.text(column, row, f"{value:.1f}" if percentages else str(int(value)), ha="center", va="center")
    figure.tight_layout()
    st.pyplot(figure)
    plt.close(figure)

    st.markdown("### Most confused pairs")
    pairs = matrix.where(~np.eye(len(matrix), dtype=bool), 0)
    confused = (
        pairs.stack()
        .rename("count")
        .reset_index()
        .rename(columns={"true_group": "true", "predicted_group": "predicted"})
        .query("count > 0")
        .sort_values("count", ascending=False)
        .head(10)
    )
    if confused.empty:
        st.write("No misclassified pairs in the evaluation set.")
    else:
        confused.insert(0, "pair", confused["true"] + " -> " + confused["predicted"])
        st.dataframe(confused[["pair", "count"]], hide_index=True)

    st.markdown("### Confidence analysis")
    if not predictions.empty:
        figure, axis = plt.subplots()
        for correct, label, color in ((True, "Correct", "#2e8b57"), (False, "Wrong", "#d9534f")):
            values = predictions.loc[predictions["correct"].eq(correct), "confidence"]
            if len(values):
                axis.hist(values, bins=np.linspace(0, 1, 11), alpha=0.6, label=label, color=color)
        axis.set_xlabel("Prediction confidence")
        axis.set_ylabel("Tickets")
        axis.legend()
        st.pyplot(figure)
        plt.close(figure)

    thresholds = _threshold_table(predictions, confidence_threshold)
    selected_index = np.isclose(thresholds["threshold"], confidence_threshold)
    st.dataframe(
        thresholds.style.format({"coverage": "{:.1%}", "accuracy": "{:.1%}"}).apply(
            lambda row: [
                "background-color: #fff3cd" if selected_index[row.name] else ""
            ]
            * len(row),
            axis=1,
        ),
        hide_index=True,
    )
    st.line_chart(thresholds.set_index("threshold")[["coverage", "accuracy"]])

    st.markdown("### Misclassified tickets")
    group_options = ["All"] + sorted(set(predictions["true_group"]) | set(predictions["predicted_group"]))
    true_filter = st.selectbox("True group", group_options, key="report-true-group")
    predicted_filter = st.selectbox("Predicted group", group_options, key="report-predicted-group")
    confidence_range = st.slider(
        "Confidence range",
        min_value=0.0,
        max_value=1.0,
        value=(0.0, 1.0),
        step=0.05,
        key="report-confidence-range",
    )
    errors = predictions.loc[~predictions["correct"]].copy()
    if true_filter != "All":
        errors = errors[errors["true_group"].eq(true_filter)]
    if predicted_filter != "All":
        errors = errors[errors["predicted_group"].eq(predicted_filter)]
    errors = errors[errors["confidence"].between(*confidence_range)]
    display_columns = ["description", "true_group", "predicted_group", "confidence"]
    st.dataframe(errors[display_columns], hide_index=True, width="stretch")
    st.download_button(
        "Download misclassified CSV",
        errors[display_columns].to_csv(index=False),
        file_name="misclassified_tickets.csv",
        mime="text/csv",
    )

    st.markdown("### Top keywords per group")
    try:
        keyword_model = _load_keyword_model(model_dir)
        vectorizer = keyword_model.named_steps["tfidf"]
        classifier = keyword_model.named_steps["classifier"]
        terms = vectorizer.get_feature_names_out()
        selected_group = st.selectbox("Assignment group", classifier.classes_, key="keyword-group")
        group_index = list(classifier.classes_).index(selected_group)
        coefficients = classifier.coef_[group_index]
        keywords = pd.DataFrame(
            {"keyword": terms, "coefficient": coefficients}
        ).nlargest(10, "coefficient")
        st.dataframe(keywords, hide_index=True, width="stretch")
    except (FileNotFoundError, AttributeError, KeyError, ValueError):
        st.info("Top-keyword details are unavailable for the selected model.")

    st.markdown("### Data overview")
    before = metrics.get("group_counts_before_merge", {})
    after = metrics.get("group_counts", {})
    if before:
        overview = pd.DataFrame(
            [
                {"group": group, "before merging": count, "after merging": after.get(group, 0)}
                for group, count in before.items()
            ]
        )
        if "OTHER" in after and "OTHER" not in before:
            overview = pd.concat(
                [
                    overview,
                    pd.DataFrame(
                        [{"group": "OTHER", "before merging": 0, "after merging": after["OTHER"]}]
                    ),
                ],
                ignore_index=True,
            )
        st.bar_chart(overview.set_index("group"))
    merged = metrics.get("merged_groups", [])
    st.write("Merged into OTHER:", ", ".join(merged) if merged else "None")

    if metrics.get("original_group_available"):
        st.markdown("### Original vs final group")
        process_col, model_accuracy_col = st.columns(2)
        process_col.metric(
            "Original group matched final",
            f"{metrics['original_group_accuracy']:.1%}",
        )
        model_accuracy_col.metric("Model accuracy", f"{metrics['accuracy']:.1%}")

    st.markdown("### Retraining history")
    history = report["history"]
    if not history.empty and "macro_f1" in history:
        st.line_chart(history.set_index("date")[["macro_f1"]])
    else:
        st.info("No retraining history is available yet.")

    st.download_button(
        "Download report (Excel)",
        _excel_report(metrics, predictions, thresholds),
        file_name="ticket_model_report.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
