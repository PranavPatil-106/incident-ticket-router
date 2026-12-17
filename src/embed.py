"""Sentence embeddings from Ollama on this computer; ticket text never leaves the machine."""
import json
from functools import lru_cache
from http.client import HTTPConnection

import numpy as np
from sklearn.base import BaseEstimator, TransformerMixin

# Changing the model changes the vectors, so the models must be retrained afterwards.
OLLAMA_MODEL = "nomic-embed-text"
TASK = "classification: "  # nomic-embed-text expects a task name before each text.


@lru_cache(maxsize=50_000)
def _embed(text: str) -> np.ndarray:
    """Return the normalised vector; cached so cross-validation folds can reuse it."""
    # A direct connection ignores proxy settings, which could send tickets elsewhere.
    # The first load after installing can take minutes on a computer short of memory.
    connection = HTTPConnection("127.0.0.1", 11434, timeout=600)
    try:
        body = json.dumps({"model": OLLAMA_MODEL, "input": TASK + text})
        connection.request("POST", "/api/embed", body, {"Content-Type": "application/json"})
        response = connection.getresponse()
        result = json.loads(response.read())
    except ConnectionRefusedError:
        raise OSError("Ollama is not running. Start the Ollama app, then try again.") from None
    finally:
        connection.close()
    if response.status == 404:
        raise OSError(f"Ollama does not have the embedding model. Run: ollama pull {OLLAMA_MODEL}")
    if response.status != 200:
        raise OSError(f"Ollama could not embed the text: {result.get('error')}")
    return np.array(result["embeddings"][0])


class SentenceEmbedder(TransformerMixin, BaseEstimator):
    """Stateless scikit-learn step turning texts into embedding vectors."""

    def fit(self, texts, labels=None):
        return self

    def transform(self, texts) -> np.ndarray:
        return np.vstack([_embed(text) for text in texts])

    def __sklearn_is_fitted__(self) -> bool:
        return True
