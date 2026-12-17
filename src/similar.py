"""Find past tickets that resemble a new one."""
from typing import Any

from src.clean import clean_text
from src.embed import SentenceEmbedder
from src.report import load_evaluation


def similar_tickets(text: str, limit: int = 5) -> list[dict[str, Any]]:
    """Return the closest distinct training tickets and the team that got each."""
    _, tickets = load_evaluation("Sentence Embeddings")
    tickets = tickets.drop_duplicates(["description", "true_group"])
    embedder = SentenceEmbedder()
    scores = (
        embedder.transform(tickets["description"])
        @ embedder.transform([clean_text(text)])[0]
    )
    return [
        {
            "description": tickets["description"].iloc[index],
            "group": tickets["true_group"].iloc[index],
            "similarity": float(scores[index]),
        }
        for index in scores.argsort()[::-1][:limit]
    ]
