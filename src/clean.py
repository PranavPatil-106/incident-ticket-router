import re
from pathlib import Path

import pandas as pd

from src.config import DATA_DIR, MIN_GROUP_SIZE

REQUIRED_COLUMNS = ("incident_number", "description", "final_group")
OPTIONAL_COLUMNS = ("original_group", "reassigned_group", "opened", "closed")
HEADER_ALIASES = {
    "incident number": "incident_number",
    "incident_number": "incident_number",
    "description": "description",
    "short description": "description",
    "final group": "final_group",
    "final_group": "final_group",
    "assignment group": "original_group",
    "assignment_group": "original_group",
    "original group": "original_group",
    "original_group": "original_group",
    "reassigned_group": "reassigned_group",
    "opened": "opened",
    "closed": "closed",
}


def clean_text(text: object) -> str:
    """Normalize an incident description and remove sensitive identifiers."""
    value = "" if pd.isna(text) else str(text)
    value = value.lower()
    value = re.sub(r"\([^)]*\)|\[[^\]]*\]|\{[^}]*\}", " ", value)
    value = re.sub(r"\binc\d+\b", " ", value, flags=re.IGNORECASE)
    value = re.sub(r"\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b", " ", value)
    value = re.sub(
        r"\b(?:\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4})\b",
        " ",
        value,
    )
    value = re.sub(r"(?<!\w)\+?\d(?:[\d\s().-]*\d){6,}(?!\w)", " ", value)
    value = re.sub(r"\b\d{5,}\b", " ", value)
    value = re.sub(r"[^\w\s]|_", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def template_key(text: str) -> str:
    """Mask tokens containing digits so repeated job alerts share one key."""
    return re.sub(r"\S*\d\S*", "#", text)


def _read_file(path: Path) -> pd.DataFrame:
    if path.suffix.lower() == ".csv":
        frame = pd.read_csv(path, dtype=str)
    else:
        frame = pd.read_excel(path, dtype=str)

    renamed = {}
    for column in frame.columns:
        header = re.sub(r"\s+", " ", str(column).strip().lower())
        normalized = HEADER_ALIASES.get(header)
        if normalized:
            renamed[column] = normalized
    frame = frame.rename(columns=renamed)

    generated = pd.Series([f"{path.name}-{row}" for row in range(2, len(frame) + 2)], index=frame.index)
    if "incident_number" in frame.columns:
        frame["incident_number"] = frame["incident_number"].fillna(generated)
    else:
        frame["incident_number"] = generated

    missing = [column for column in REQUIRED_COLUMNS if column not in frame.columns]
    if missing:
        raise ValueError(f"{path.name} is missing required columns: {', '.join(missing)}")
    return frame.reindex(columns=REQUIRED_COLUMNS + OPTIONAL_COLUMNS)


def read_tickets(data_dir: Path = DATA_DIR) -> pd.DataFrame:
    """Load every data file as one cleaned row per incident number."""
    if not data_dir.is_dir():
        raise FileNotFoundError(f"Data folder not found: {data_dir}")

    files = sorted(
        path
        for path in data_dir.iterdir()
        if path.is_file() and path.suffix.lower() in {".csv", ".xlsx"}
    )
    if not files:
        raise FileNotFoundError(f"No .csv or .xlsx files found in {data_dir}")

    frames = [_read_file(path) for path in files]
    data = pd.concat(frames, ignore_index=True)
    for column in data.columns:
        data[column] = data[column].astype("string").str.strip()

    data = data.dropna(subset=list(REQUIRED_COLUMNS))
    data = data[
        data["incident_number"].ne("")
        & data["description"].ne("")
        & data["final_group"].ne("")
    ].copy()
    data["incident_number"] = data["incident_number"].str.upper()
    # A later import updates a ticket, but its blanks never erase known values, so
    # a reassignment seen once stays even if the ticket is exported again.
    data = data.groupby("incident_number", sort=False, as_index=False).last()
    data["final_group"] = data["reassigned_group"].fillna(data["final_group"])
    for column in ("final_group", "original_group", "reassigned_group"):
        data[column] = data[column].str.upper()
    data["description"] = data["description"].map(clean_text)
    return data[data["description"].ne("")].reset_index(drop=True)


def load_data(
    data_dir: Path = DATA_DIR,
    min_group_size: int = MIN_GROUP_SIZE,
) -> pd.DataFrame:
    """Return the tickets to train on, with small groups merged."""
    data = read_tickets(data_dir)
    # An open ticket nobody has moved yet may still turn out to be in the wrong team.
    undecided = (
        data["opened"].notna()
        & data["closed"].isna()
        & data["original_group"].eq(data["final_group"])
    )
    data = data[~undecided.fillna(False)].copy()

    counts = data["final_group"].value_counts()
    small_groups = counts[counts < min_group_size].index
    data.attrs["group_counts_before_merge"] = {
        str(key): int(value) for key, value in counts.items()
    }
    data.attrs["merged_groups"] = [str(group) for group in small_groups]
    data.loc[data["final_group"].isin(small_groups), "final_group"] = "OTHER"
    return data.reset_index(drop=True)
