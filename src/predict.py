from typing import Any

import joblib

from src.clean import clean_text
from src.train import candidate_path


def predict(texts: list[str], model_name: str, limit: int = 1) -> list[list[dict[str, Any]]]:
    """Return the most likely assignment groups for each text, best first."""
    path = candidate_path(model_name)
    if not path.is_file():
        raise FileNotFoundError("No trained model yet. Train the models first.")
    model = joblib.load(path)
    return [
        [
            {"group": str(model.classes_[index]), "confidence": float(row[index])}
            for index in (-row).argsort(kind="stable")[:limit]
        ]
        for row in model.predict_proba([clean_text(text) for text in texts])
    ]
