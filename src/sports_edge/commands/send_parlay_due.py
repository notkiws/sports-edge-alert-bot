"""Send the experimental parlay analytics block on the alert due window."""

from __future__ import annotations

import argparse
import json
import os
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sports_edge.analytics.journal import observed_evidence
from sports_edge.analytics.parlay import JournalEvidence, ParlayRecommendation, build_recommendation
from sports_edge.commands.render_telegram_dry_run import _load_selections
from sports_edge.delivery.notion import NotionClient
from sports_edge.delivery.telegram import TelegramBotClient, deliver_once
from sports_edge.reporting.parlay import render_parlay_report
from sports_edge.scheduling.dry_run import DailyReportBatch, build_daily_batches

PARLAY_SIZES = (3, 4)
MINIMUM_LEGS = 3

EvidenceFetcher = Callable[[], JournalEvidence]


@dataclass(frozen=True, slots=True)
class ParlaySendResult:
    enabled: bool
    due: int
    sent: int
    duplicates: int


def recommendations_for(
    batch: DailyReportBatch,
    evidence: JournalEvidence,
) -> list[ParlayRecommendation]:
    found: list[ParlayRecommendation] = []
    for size in PARLAY_SIZES:
        recommendation = build_recommendation(batch.selections, evidence, size=size)
        if recommendation is not None:
            found.append(recommendation)
    return found


def send_parlay_due(
    source: Path,
    state_path: Path,
    *,
    now_utc: datetime,
    environ: Mapping[str, str],
    evidence_fetcher: EvidenceFetcher,
    chat_id: str | None = None,
    client: TelegramBotClient | None = None,
    polling_window_minutes: int = 15,
) -> ParlaySendResult:
    """Send one analytics block per WIB day inside the alert due window."""

    enabled = environ.get("TELEGRAM_SENDING_ENABLED", "").casefold() == "true"
    if not enabled:
        return ParlaySendResult(enabled=False, due=0, sent=0, duplicates=0)

    token = environ.get("TELEGRAM_BOT_TOKEN", "")
    target = chat_id or environ.get("TELEGRAM_CHAT_ID", "")
    if not token or not target:
        raise RuntimeError("Telegram credentials are incomplete")

    window = timedelta(minutes=polling_window_minutes)
    due = [
        batch
        for batch in build_daily_batches(_load_selections(source))
        if batch.scheduled_for_utc <= now_utc < batch.scheduled_for_utc + window
    ]
    if not due:
        return ParlaySendResult(enabled=True, due=0, sent=0, duplicates=0)

    evidence = evidence_fetcher()
    telegram = client or TelegramBotClient(token=token)

    sent = 0
    duplicates = 0
    for batch in due:
        text = render_parlay_report(
            recommendations_for(batch, evidence),
            minimum_legs=MINIMUM_LEGS,
        )
        message_id = deliver_once(
            telegram,
            chat_id=target,
            text=text,
            delivery_key=f"parlay|{batch.local_date.isoformat()}",
            state_path=state_path,
        )
        if message_id is None:
            duplicates += 1
        else:
            sent += 1

    return ParlaySendResult(enabled=True, due=len(due), sent=sent, duplicates=duplicates)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Send experimental parlay analytics on the alert due window."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("artifacts/runtime/football-report-selections.json"),
    )
    parser.add_argument(
        "--state",
        type=Path,
        default=Path("artifacts/runtime/parlay-deliveries.jsonl"),
    )
    arguments = parser.parse_args()

    notion_token = os.environ.get("NOTION_TOKEN", "")
    database_id = os.environ.get("NOTION_DATABASE_ID", "")
    if not notion_token or not database_id:
        raise SystemExit("NOTION_TOKEN and NOTION_DATABASE_ID are required")

    notion = NotionClient(token=notion_token)
    result = send_parlay_due(
        arguments.input,
        arguments.state,
        now_utc=datetime.now(UTC),
        environ=os.environ,
        evidence_fetcher=lambda: observed_evidence(notion, database_id),
    )
    print(json.dumps(asdict(result), sort_keys=True))


if __name__ == "__main__":
    main()
