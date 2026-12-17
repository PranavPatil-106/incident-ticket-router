"""Sentence embeddings computed locally; ticket text never leaves the machine."""
from functools import lru_cache

import numpy as np
import onnxruntime
from huggingface_hub import hf_hub_download
from sklearn.base import BaseEstimator, TransformerMixin
from tokenizers import Tokenizer

MODEL_REPO = "BAAI/bge-small-en-v1.5"
MODEL_REVISION = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"
MAX_TOKENS = 256


@lru_cache(maxsize=1)
def _load() -> tuple[Tokenizer, onnxruntime.InferenceSession]:
    """Load the public model, downloading it (about 130 MB) on first use."""
    tokenizer_path, model_path = (
        hf_hub_download(MODEL_REPO, name, revision=MODEL_REVISION)
        for name in ("tokenizer.json", "onnx/model.onnx")
    )
    tokenizer = Tokenizer.from_file(tokenizer_path)
    tokenizer.enable_truncation(MAX_TOKENS)
    tokenizer.no_padding()
    session = onnxruntime.InferenceSession(
        model_path, providers=["CPUExecutionProvider"]
    )
    return tokenizer, session


@lru_cache(maxsize=50_000)
def _embed(text: str) -> np.ndarray:
    # One text at a time keeps results independent of batch padding, and lets
    # cross-validation reuse embeddings instead of recomputing them every fold.
    tokenizer, session = _load()
    ids = np.array([tokenizer.encode(text).ids], dtype=np.int64)
    hidden = session.run(
        None,
        {
            "input_ids": ids,
            "attention_mask": np.ones_like(ids),
            "token_type_ids": np.zeros_like(ids),
        },
    )[0]
    vector = hidden[0, 0]
    return vector / np.linalg.norm(vector)


class SentenceEmbedder(TransformerMixin, BaseEstimator):
    """Stateless scikit-learn step turning texts into embedding vectors."""

    def fit(self, texts, labels=None):
        return self

    def transform(self, texts) -> np.ndarray:
        return np.vstack([_embed(text) for text in texts])

    def __sklearn_is_fitted__(self) -> bool:
        return True
