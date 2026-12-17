from pathlib import Path
from typing import Any

import joblib

from src.clean import clean_text
from src.config import CONFIDENCE_THRESHOLD, MODEL_PATH


def _load_model(model_path: Path = MODEL_PATH) -> Any:
    if not model_path.is_file():
        raise FileNotFoundError(
            f"No trained model found at {model_path}. Train the model first."
        )
    return joblib.load(model_path)


def predict(
    texts: list[str],
    threshold: float = CONFIDENCE_THRESHOLD,
    model_path: Path = MODEL_PATH,
) -> list[dict[str, Any]]:
    """Predict the most likely assignment group and review status per text."""
    model = _load_model(model_path)
    cleaned = [clean_text(text) for text in texts]
    probabilities = model.predict_proba(cleaned)
    groups = model.named_steps["classifier"].classes_
    results = []
    for row in probabilities:
        best_index = int(row.argmax())
        confidence = float(row[best_index])
        results.append(
            {
                "group": str(groups[best_index]),
                "confidence": confidence,
                "needs_human": confidence < threshold,
            }
        )
    return results


def top_predictions(
    text: str,
    limit: int = 3,
    model_path: Path = MODEL_PATH,
) -> list[dict[str, Any]]:
    """Return the highest-probability assignment groups for one description."""
    model = _load_model(model_path)
    probabilities = model.predict_proba([clean_text(text)])[0]
    groups = model.named_steps["classifier"].classes_
    indices = probabilities.argsort()[::-1][:limit]
    return [
        {"group": str(groups[index]), "confidence": float(probabilities[index])}
        for index in indices
    ]
