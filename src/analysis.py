"""Monthly insights from the imported tickets."""
import json
from typing import Any

import pandas as pd
from sklearn.cluster import KMeans
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, CountVectorizer

from src.clean import read_tickets
from src.config import DATA_DIR, MODEL_DIR, RANDOM_STATE
from src.embed import SentenceEmbedder
from src.report import load_evaluation

# Exports include a few tickets from neighbouring months; too few to chart.
MIN_MONTH = 10
HOURS = 3
FILLER = {"client", "clients", "kindly", "assist", "please", "advise", "good", "day", "hi", "need", "needs"}


def _tickets(month: str) -> pd.DataFrame:
    """All tickets, or those opened in one YYYY-MM month."""
    data = read_tickets(DATA_DIR)
    data["opened"] = pd.to_datetime(data["opened"], errors="coerce")
    data["closed"] = pd.to_datetime(data["closed"], errors="coerce")
    data["month"] = data["opened"].dt.strftime("%Y-%m")
    data["wrong"] = (
        data["original_group"].notna() & data["original_group"].ne(data["final_group"])
    ).fillna(False).astype(bool)
    return data[data["month"].eq(month)] if month else data


def _closing_time(data: pd.DataFrame) -> dict[str, Any]:
    hours = (data["closed"] - data["opened"]).dt.total_seconds() / 3600
    hours = hours[hours >= 0]
    return {"tickets": len(hours), "median_hours": float(hours.median()) if len(hours) else None}


def _model_comparison(data: pd.DataFrame) -> dict[str, Any] | None:
    """Compare first assignments with the default model on the same tickets."""
    path = MODEL_DIR / "comparison.json"
    if not path.is_file():
        return None
    _, results = load_evaluation(json.loads(path.read_text(encoding="utf-8"))["active_model"])
    results = results.assign(
        model_right=results["correct"] & results["predicted_group"].ne("OTHER")
    )
    both = data.merge(results[["incident_number", "model_right"]], on="incident_number")
    if both.empty:
        return None
    wrong = both[both["wrong"]]
    return {
        "tickets": len(both),
        "people": float((~both["wrong"]).mean()),
        "model": float(both["model_right"].mean()),
        "wrong": len(wrong),
        "caught": int(wrong["model_right"].sum()),
    }


def overview(month: str = "") -> dict[str, Any]:
    everything = _tickets("")
    data = everything[everything["month"].eq(month)] if month else everything
    known = data[data["original_group"].notna()]  # tickets whose first team is recorded
    by_month = everything.groupby("month").agg(tickets=("wrong", "size"), wrong=("wrong", "sum"))
    first = known.groupby("original_group").agg(received=("wrong", "size"), wrong=("wrong", "sum"))
    routes = known[known["wrong"]].groupby(["original_group", "final_group"]).size()
    opened = data["opened"].dropna()
    grid = pd.crosstab(opened.dt.day_of_week, opened.dt.hour // HOURS).reindex(
        index=range(7), columns=range(24 // HOURS), fill_value=0
    )
    return {
        "months": [
            {"month": name, "tickets": int(row.tickets), "wrong": int(row.wrong), "charted": bool(row.tickets >= MIN_MONTH)}
            for name, row in by_month.iterrows()
        ],
        "tickets": len(data),
        "tracked": len(known),
        "wrong": int(known["wrong"].sum()),
        "open": int((data["opened"].notna() & data["closed"].isna()).sum()),
        "closing": {
            "right": _closing_time(known[~known["wrong"]]),
            "wrong": _closing_time(known[known["wrong"]]),
        },
        "comparison": _model_comparison(known),
        "routes": [
            {"from": source, "to": target, "tickets": int(count)}
            for (source, target), count in routes.sort_values(ascending=False, kind="stable").items()
        ],
        "first_teams": [
            {"group": group, "received": int(row.received), "wrong": int(row.wrong)}
            for group, row in first.sort_values(["wrong", "received"], ascending=False).iterrows()
        ],
        "teams": [
            {"group": group, "tickets": int(count)}
            for group, count in data["final_group"].value_counts().items()
        ],
        "busy": grid.to_numpy().tolist() if len(opened) else None,
    }


def issues(month: str = "") -> list[dict[str, Any]]:
    """Group tickets with similar meaning and describe each group."""
    data = _tickets(month).reset_index(drop=True)
    if len(data) < 20:
        return []
    vectors = SentenceEmbedder().transform(data["description"])
    model = KMeans(
        n_clusters=min(12, len(data) // 10), n_init=5, random_state=RANDOM_STATE
    ).fit(vectors)
    distance = model.transform(vectors)
    words = CountVectorizer(
        binary=True, token_pattern=r"\b[a-z]{3,}\b", stop_words=list(ENGLISH_STOP_WORDS | FILLER)
    )
    present = pd.DataFrame(
        words.fit_transform(data["description"]).toarray(), columns=words.get_feature_names_out()
    )
    result = []
    for cluster in range(model.n_clusters):
        member = model.labels_ == cluster
        tickets = data[member]
        distinctive = present[member].mean() - present[~member].mean()
        closest = tickets.assign(distance=distance[member, cluster]).sort_values("distance")
        teams = tickets["final_group"].value_counts()
        tracked = tickets[tickets["original_group"].notna()]
        result.append(
            {
                "words": distinctive.nlargest(4).index.tolist(),
                "tickets": len(tickets),
                "examples": closest["description"].drop_duplicates().head(3).tolist(),
                "team": teams.index[0],
                "team_share": float(teams.iloc[0] / len(tickets)),
                "teams": len(teams),
                "tracked": len(tracked),
                "wrong": int(tracked["wrong"].sum()),
            }
        )
    return sorted(result, key=lambda item: -item["tickets"])
