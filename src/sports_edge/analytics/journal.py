"""Read settled journal rows into observed performance evidence."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from sports_edge.analytics.parlay import JournalEvidence, evidence_from_rows
from sports_edge.delivery.notion import NotionClient

ONE_X_TWO_PREDICTIONS = frozenset({"Home Win", "Away Win", "Draw"})
BACKED_SIDE = {"Home Win": "Home", "Away Win": "Away"}


def _select(properties: Mapping[str, Any], name: str) -> str:
    prop = properties.get(name) or {}
    return str((prop.get("select") or {}).get("name") or "")


def _text(properties: Mapping[str, Any], name: str) -> str:
    prop = properties.get(name) or {}
    parts = prop.get("rich_text") or prop.get("title") or []
    return "".join(str(part.get("plain_text", "")) for part in parts).strip()


def market_of_prediction(prediction: str) -> str | None:
    if prediction in ONE_X_TWO_PREDICTIONS:
        return "1X2"
    if prediction in {"Over 2.5", "Under 2.5"}:
        return "TOTAL_2_5"
    return None


def records_from_rows(
    rows: list[Mapping[str, Any]],
) -> list[dict[str, object]]:
    records: list[dict[str, object]] = []
    for row in rows:
        properties = row.get("properties") or {}
        result = _select(properties, "Result")
        if result not in {"Correct", "Incorrect"}:
            continue
        league = _select(properties, "League")
        prediction = _select(properties, "Prediction")
        market = market_of_prediction(prediction)
        if not league or market is None:
            continue
        side = BACKED_SIDE.get(prediction)
        backed = _text(properties, side) if side else ""
        records.append(
            {
                "league": league,
                "market": market,
                "grade": _select(properties, "Grade"),
                "backed_club": backed or None,
                "correct": result == "Correct",
            }
        )
    return records


def observed_evidence(
    client: NotionClient,
    database_id: str,
) -> JournalEvidence:
    """Aggregate the live journal; safe to call before every send."""

    return evidence_from_rows(records_from_rows(client.query_database(database_id)))
