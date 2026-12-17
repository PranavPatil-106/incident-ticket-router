import json
import shutil
from datetime import datetime
from pathlib import Path

import joblib
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from sklearn.model_selection import StratifiedGroupKFold, cross_val_predict
from sklearn.naive_bayes import ComplementNB
from sklearn.pipeline import Pipeline
from sklearn.svm import LinearSVC

from src.clean import load_data, template_key
from src.config import MIN_GROUP_SIZE, MODEL_DIR, RANDOM_STATE
from src.embed import SentenceEmbedder

MODEL_NAMES = (
    "Sentence Embeddings",
    "Logistic Regression",
    "Calibrated LinearSVC",
    "Complement Naive Bayes",
)


def candidate_path(model_name: str, suffix: str = ".joblib") -> Path:
    """Location of a model's saved files; its name is checked first."""
    if model_name not in MODEL_NAMES:
        raise ValueError(f"Unknown model: {model_name}")
    slug = model_name.lower().replace(" ", "_")
    return MODEL_DIR / "candidates" / f"{slug}{suffix}"


def create_pipeline(model_name: str) -> Pipeline:
    if model_name == "Sentence Embeddings":
        return Pipeline(
            [
                ("embed", SentenceEmbedder()),
                ("classifier", LogisticRegression(C=10, max_iter=3000)),
            ]
        )
    classifier = {
        "Logistic Regression": LogisticRegression(
            class_weight="balanced", max_iter=1000, random_state=RANDOM_STATE
        ),
        "Calibrated LinearSVC": CalibratedClassifierCV(
            LinearSVC(class_weight="balanced", random_state=RANDOM_STATE), cv=3
        ),
        "Complement Naive Bayes": ComplementNB(),
    }[model_name]
    tfidf = TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True)
    return Pipeline([("tfidf", tfidf), ("classifier", classifier)])


def _evaluate(model_name: str, data: pd.DataFrame, folds: list) -> pd.DataFrame:
    """Predict every ticket with a model that was not trained on it."""
    texts, labels = data["description"].tolist(), data["final_group"].to_numpy()
    probabilities = cross_val_predict(
        create_pipeline(model_name), texts, labels, cv=folds, method="predict_proba"
    )
    groups = sorted(set(labels))
    predicted = [groups[index] for index in probabilities.argmax(axis=1)]
    return pd.DataFrame(
        {
            "incident_number": data["incident_number"],
            "description": data["description"],
            "true_group": labels,
            "predicted_group": predicted,
            "confidence": probabilities.max(axis=1),
            "correct": labels == predicted,
        }
    )


def train(min_group_size: int = MIN_GROUP_SIZE) -> None:
    """Train and evaluate every model, then activate the most accurate one."""
    data = load_data(min_group_size=min_group_size)
    if data.empty:
        raise ValueError("No usable incidents remain after cleaning.")
    counts = data["final_group"].value_counts()
    if counts.size < 2:
        raise ValueError("Training requires at least two assignment groups.")
    if counts.min() < 5:
        raise ValueError(
            "Each assignment group must have at least 5 incidents for "
            "stratified 5-fold cross-validation."
        )

    # Keep near-duplicate tickets in one fold; otherwise copies of a training
    # ticket land in the test set and inflate the scores.
    folds = list(
        StratifiedGroupKFold(
            n_splits=5, shuffle=True, random_state=RANDOM_STATE
        ).split(data, data["final_group"], groups=data["description"].map(template_key))
    )
    holdout = data.iloc[folds[0][1]].dropna(subset=["original_group"])
    metrics = {
        "row_count": len(data),
        "groups": sorted(counts.index),
        "group_counts_before_merge": data.attrs["group_counts_before_merge"],
        "merged_groups": data.attrs["merged_groups"],
        "min_group_size": min_group_size,
        "original_group_accuracy": (
            float(holdout["original_group"].eq(holdout["final_group"]).mean())
            if len(holdout)
            else None
        ),
        "training_date": datetime.now().astimezone().isoformat(timespec="seconds"),
    }

    (MODEL_DIR / "candidates").mkdir(parents=True, exist_ok=True)
    results = {}
    for name in MODEL_NAMES:
        results[name] = _evaluate(name, data, folds)
        model = create_pipeline(name).fit(data["description"].tolist(), data["final_group"].to_numpy())
        joblib.dump(model, candidate_path(name))
        candidate_path(name, "_metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
        results[name].to_csv(candidate_path(name, "_cv_predictions.csv"), index=False)

    best = max(results, key=lambda name: results[name]["correct"].mean())
    select_model(best)
    _append_history(metrics, results[best].iloc[folds[0][1]])


def _append_history(metrics: dict, holdout: pd.DataFrame) -> None:
    path = MODEL_DIR / "history.csv"
    entry = {
        "date": metrics["training_date"],
        "rows": metrics["row_count"],
        "accuracy": holdout["correct"].mean(),
        "macro_f1": f1_score(
            holdout["true_group"], holdout["predicted_group"], average="macro", zero_division=0
        ),
    }
    pd.DataFrame([entry]).to_csv(path, mode="a", header=not path.exists(), index=False)


def select_model(model_name: str) -> None:
    """Make a trained model the default and keep a timestamped copy of it."""
    source = candidate_path(model_name)
    if not source.is_file():
        raise FileNotFoundError("Train the models before selecting one.")
    shutil.copy2(source, MODEL_DIR / "model.joblib")
    shutil.copy2(source, MODEL_DIR / f"model_{datetime.now():%Y%m%d_%H%M%S_%f}.joblib")
    (MODEL_DIR / "comparison.json").write_text(
        json.dumps({"active_model": model_name}), encoding="utf-8"
    )
