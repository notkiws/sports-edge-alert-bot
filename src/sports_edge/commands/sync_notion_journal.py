"""Sync settled football predictions into the Notion journal."""

from __future__ import annotations

import argparse
import json
import os
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from sports_edge.delivery.notion import NotionClient
from sports_edge.journal.notion import (
    build_journal_row,
    competition_code,
    existing_row_keys,
    journal_key,
    notion_properties,
)

ResultsFetcher = Callable[[str, date, date], Mapping[str, Any]]


class SyncError(RuntimeError):
    """Raised when the journal sync cannot run."""


@dataclass(frozen=True, slots=True)
class SyncSummary:
    enabled: bool
    records: int
    written: int
    skipped_existing: int
    skipped_unsettled: int


def load_sent_records(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    records: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        item: object = json.loads(line)
        if not isinstance(item, dict):
            raise SyncError("sent selection log contains a non-object record")
        records.append(item)
    return records


def _result_lookup(payload: Mapping[str, Any]) -> dict[tuple[str, str], tuple[int, int]]:
    lookup: dict[tuple[str, str], tuple[int, int]] = {}
    matches = payload.get("matches")
    if not isinstance(matches, list):
        raise SyncError("provider payload must contain a matches list")
    for match in matches:
        if not isinstance(match, dict) or match.get("status") != "FINISHED":
            continue
        full_time = (match.get("score") or {}).get("fullTime") or {}
        home_goals = full_time.get("home")
        away_goals = full_time.get("away")
        if not isinstance(home_goals, int) or not isinstance(away_goals, int):
            continue
        home = str((match.get("homeTeam") or {}).get("name", ""))
        away = str((match.get("awayTeam") or {}).get("name", ""))
        lookup[(home, away)] = (home_goals, away_goals)
    return lookup


def sync_notion_journal(
    sent_log_path: Path,
    *,
    now_utc: datetime,
    environ: Mapping[str, str],
    results_fetcher: ResultsFetcher,
    notion_client: NotionClient | None = None,
    dry_run: bool = False,
) -> SyncSummary:
    """Write one journal row per settled prediction, skipping existing rows."""

    token = environ.get("NOTION_TOKEN", "")
    database_id = environ.get("NOTION_DATABASE_ID", "")
    if not token or not database_id:
        return SyncSummary(
            enabled=False,
            records=0,
            written=0,
            skipped_existing=0,
            skipped_unsettled=0,
        )

    records = [
        record
        for record in load_sent_records(sent_log_path)
        if datetime.fromisoformat(str(record["kickoff_utc"])) <= now_utc
    ]
    if not records:
        return SyncSummary(
            enabled=True,
            records=0,
            written=0,
            skipped_existing=0,
            skipped_unsettled=0,
        )

    client = notion_client or NotionClient(token=token)
    known = existing_row_keys(client.query_database(database_id))
    pending = [record for record in records if journal_key(record) not in known]
    skipped_existing = len(records) - len(pending)
    if not pending:
        return SyncSummary(
            enabled=True,
            records=len(records),
            written=0,
            skipped_existing=skipped_existing,
            skipped_unsettled=0,
        )

    kickoff_dates = [
        date.fromisoformat(str(record["kickoff_utc"])[:10]) for record in pending
    ]
    date_from = min(kickoff_dates) - timedelta(days=1)
    date_to = max(kickoff_dates) + timedelta(days=2)

    results: dict[tuple[str, str], tuple[int, int]] = {}
    for competition in sorted({str(record["competition"]) for record in pending}):
        code = competition_code(competition)
        if code is None:
            continue
        results.update(_result_lookup(results_fetcher(code, date_from, date_to)))

    written = 0
    skipped_unsettled = 0
    for record in pending:
        score = results.get((str(record["home_team"]), str(record["away_team"])))
        if score is None:
            skipped_unsettled += 1
            continue
        row = build_journal_row(record, home_goals=score[0], away_goals=score[1])
        if row.key in known:
            skipped_existing += 1
            continue
        if not dry_run:
            client.create_page(database_id, notion_properties(row))
            known.add(row.key)
        written += 1

    return SyncSummary(
        enabled=True,
        records=len(records),
        written=written,
        skipped_existing=skipped_existing,
        skipped_unsettled=skipped_unsettled,
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Sync settled football predictions into the Notion journal."
    )
    parser.add_argument(
        "--sent-log",
        type=Path,
        default=Path("artifacts/runtime/telegram-sent-selections.jsonl"),
    )
    parser.add_argument(
        "--database-id",
        default=os.environ.get("NOTION_DATABASE_ID", ""),
    )
    parser.add_argument("--dry-run", action="store_true")
    arguments = parser.parse_args()

    from sports_edge.providers.football_data_org_client import FootballDataOrgClient

    api_key = os.environ.get("FOOTBALL_DATA_API_KEY")
    if not api_key:
        raise SystemExit("FOOTBALL_DATA_API_KEY is not set")
    client = FootballDataOrgClient(api_key=api_key)

    environ = {
        "NOTION_TOKEN": os.environ.get("NOTION_TOKEN", ""),
        "NOTION_DATABASE_ID": arguments.database_id,
    }
    summary = sync_notion_journal(
        arguments.sent_log,
        now_utc=datetime.now(UTC),
        environ=environ,
        results_fetcher=lambda code, date_from, date_to: (
            client.fetch_competition_matches_between(code, date_from, date_to)
        ),
        dry_run=arguments.dry_run,
    )
    print(json.dumps(asdict(summary), sort_keys=True))


if __name__ == "__main__":
    main()
