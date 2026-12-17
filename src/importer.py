"""Combine a month's two exports and add the result to the data folder.

The incident list holds the team each ticket was first given to. The reassigned
list holds the correct team for tickets that were first sent to the wrong one.
"""
import io
import re
from datetime import datetime
from typing import Any

import pandas as pd

from src.clean import clean_text, read_tickets
from src.config import DATA_DIR

# Automated job and monitoring messages, not tickets written by people.
ALERT = r"\b(?:abended|latesub) in '|^\s*job deleted\b|\bopen problem p-\d"

# Accepted headers for each field. Staff names and other columns are not kept.
INCIDENTS = {
    "incident_number": ("number", "incident number"),
    "description": ("short description", "description"),
    "original_group": ("assignment group",),
    "opened": ("opened",),
    "closed": ("closed",),
}
REASSIGNED = {
    "incident_number": ("incident number", "number"),
    "description": ("description", "short description"),
    "original_group": ("assignment group", "assignement group"),
    "reassigned_group": ("reassign group", "reassigned group"),
}


def read_table(content: bytes, filename: str) -> pd.DataFrame:
    if filename.lower().endswith(".xlsx"):
        return pd.read_excel(io.BytesIO(content), dtype=str)
    try:
        return pd.read_csv(io.BytesIO(content), dtype=str)
    except UnicodeDecodeError:  # CSV saved by Excel on Windows
        return pd.read_csv(io.BytesIO(content), dtype=str, encoding="cp1252")


def _pick_columns(raw: pd.DataFrame, fields: dict, name: str) -> pd.DataFrame:
    headers = {re.sub(r"[\s_]+", " ", str(column)).strip().lower(): column for column in raw}
    found = {
        field: next((headers[alias] for alias in aliases if alias in headers), None)
        for field, aliases in fields.items()
    }
    missing = [fields[field][0].title() for field, column in found.items() if column is None]
    if missing:
        raise ValueError(f"The {name} file has no column named: {', '.join(missing)}.")
    table = pd.DataFrame(
        {field: raw[column].fillna("").str.strip() for field, column in found.items()}
    )
    for field in ("incident_number", "original_group", "reassigned_group"):
        if field in table:
            table[field] = table[field].str.upper()
    return table


def parse_dates(values: pd.Series) -> pd.Series:
    """Read day-first text dates, and the ISO form Excel date cells arrive in."""
    iso = values.str.match(r"\d{4}-")
    return pd.to_datetime(values.where(iso), format="ISO8601", errors="coerce").fillna(
        pd.to_datetime(values.where(~iso), format="mixed", dayfirst=True, errors="coerce")
    )


def prepare(
    incidents: tuple[bytes, str], reassigned: tuple[bytes, str]
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Return the combined, cleaned tickets and a summary for the user to check."""
    raw = read_table(*incidents)
    if any(re.match(r"reassign", str(column).strip(), re.IGNORECASE) for column in raw):
        raise ValueError("The first file looks like the reassigned list. Swap the two files.")
    first = _pick_columns(raw, INCIDENTS, "incident list")
    raw_moved = read_table(*reassigned)
    moved = _pick_columns(raw_moved, REASSIGNED, "reassigned list")

    # A ticket moved twice ends with the correct team, so the latest row wins.
    date = next((column for column in raw_moved if str(column).strip().lower() == "date"), None)
    if date is not None:
        order = parse_dates(raw_moved[date].fillna("").str.strip())
        moved = moved.loc[order.sort_values(kind="stable", na_position="first").index]
    moved = moved[moved["incident_number"].ne("") & moved["reassigned_group"].ne("")]
    moved = moved.drop_duplicates("incident_number", keep="last").set_index("incident_number")

    unmatched = moved[~moved.index.isin(first["incident_number"])]
    # Tickets moved now but opened in an earlier month are only in the second file.
    data = pd.concat([first, unmatched.reset_index()], ignore_index=True).fillna("")
    correct = data["incident_number"].map(moved["reassigned_group"]).fillna("")
    data["reassigned_group"] = correct.where(correct.ne(data["original_group"]), "")
    data["final_group"] = correct.where(correct.ne(""), data["original_group"])

    original_text = data["description"]
    data["description"] = original_text.map(clean_text)
    bad_dates = 0
    for field in ("opened", "closed"):
        dates = parse_dates(data[field])
        bad_dates += int((data[field].ne("") & dates.isna()).sum())
        data[field] = dates.dt.strftime("%Y-%m-%d %H:%M").fillna("")

    checks = {
        "No incident number": data["incident_number"].eq(""),
        "No description": data["description"].eq(""),
        "No team": data["final_group"].eq(""),
        "Automated alert": original_text.str.contains(ALERT, case=False, regex=True),
        "Repeated in this file": data["incident_number"].duplicated(keep="last"),
    }
    keep = pd.Series(True, index=data.index)
    removed = []
    for reason, failed in checks.items():
        hit = keep & failed
        keep &= ~failed
        if hit.any():
            examples = original_text[hit].str[:160].loc[lambda text: text.ne("")]
            removed.append(
                {"reason": reason, "count": int(hit.sum()), "examples": examples.head(3).tolist()}
            )
    data = data[keep]

    try:
        existing = read_tickets(DATA_DIR)
    except FileNotFoundError:
        existing = pd.DataFrame(columns=["incident_number", "description", "final_group", "original_group"])
    known_teams = set(existing["final_group"]) | set(existing["original_group"].dropna())
    # Tickets cleaned by hand earlier have no incident number, so only text can match them.
    by_hand = existing[existing["original_group"].isna()]
    by_hand_tickets = set(zip(by_hand["description"], by_hand["final_group"]))
    is_reassigned = data["reassigned_group"].ne("")
    teams = data["final_group"].value_counts()
    return data, {
        "total": len(first) + len(unmatched),
        "kept": len(data),
        "updated": int(data["incident_number"].isin(existing["incident_number"]).sum()),
        "reassigned": int(is_reassigned.sum()),
        "open": int((data["opened"].ne("") & data["closed"].eq("") & ~is_reassigned).sum()),
        "unmatched": int(data["incident_number"].isin(unmatched.index).sum()),
        "bad_dates": bad_dates,
        "same_text": sum(
            pair in by_hand_tickets for pair in zip(data["description"], data["final_group"])
        ),
        "removed": removed,
        "teams": [
            {"group": group, "count": int(count), "new": bool(known_teams) and group not in known_teams}
            for group, count in teams.items()
        ],
        "sample": data.loc[
            is_reassigned.sort_values(ascending=False, kind="stable").index,
            ["incident_number", "description", "original_group", "final_group"],
        ].head(6).to_dict("records"),
    }


def save(data: pd.DataFrame) -> str:
    if data.empty:
        raise ValueError("There are no tickets to import.")
    DATA_DIR.mkdir(exist_ok=True)
    path = DATA_DIR / f"import_{datetime.now():%Y%m%d_%H%M%S}.csv"
    with path.open("x", encoding="utf-8", newline="") as file:  # never overwrite
        data.to_csv(file, index=False)
    return path.name
