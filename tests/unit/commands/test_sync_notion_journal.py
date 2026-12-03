import json
from datetime import UTC, date, datetime
from pathlib import Path

from sports_edge.commands.sync_notion_journal import sync_notion_journal

NOW = datetime(2026, 9, 14, 12, tzinfo=UTC)


def record(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "delivery_key": "football|2026-09-12T13:30:00+00:00|Borussia Dortmund|SC Paderborn 07|1X2",
        "message_id": 1,
        "sent_at_utc": "2026-09-12T10:30:00+00:00",
        "competition": "Bundesliga",
        "kickoff_utc": "2026-09-12T13:30:00+00:00",
        "home_team": "Borussia Dortmund",
        "away_team": "SC Paderborn 07",
        "market": "1X2",
        "selection_en": "HOME",
        "selection_id": "TUAN RUMAH",
        "probability": 0.745,
        "historical_hit_rate": 0.7857,
        "historical_sample_size": 70,
        "grade": "C",
    }
    base.update(overrides)
    return base


class FakeNotion:
    def __init__(self, existing: list[dict[str, object]] | None = None) -> None:
        self.created: list[tuple[str, dict[str, object]]] = []
        self._existing = existing or []

    def query_database(self, database_id: str, *, page_size: int = 100):
        return self._existing

    def create_page(self, database_id: str, properties: dict[str, object]) -> str:
        self.created.append((database_id, properties))
        return f"page-{len(self.created)}"


def results(code: str, date_from: date, date_to: date):
    return {
        "matches": [
            {
                "status": "FINISHED",
                "homeTeam": {"name": "Borussia Dortmund"},
                "awayTeam": {"name": "SC Paderborn 07"},
                "score": {"fullTime": {"home": 3, "away": 0}},
            }
        ]
    }


def write_log(tmp_path: Path, *records: dict[str, object]) -> Path:
    path = tmp_path / "sent.jsonl"
    path.write_text("\n".join(json.dumps(item) for item in records) + "\n")
    return path


def test_disabled_without_credentials(tmp_path: Path) -> None:
    summary = sync_notion_journal(
        write_log(tmp_path, record()),
        now_utc=NOW,
        environ={},
        results_fetcher=results,
    )

    assert summary.enabled is False
    assert summary.written == 0


def test_writes_one_row_per_settled_prediction(tmp_path: Path) -> None:
    notion = FakeNotion()
    summary = sync_notion_journal(
        write_log(tmp_path, record()),
        now_utc=NOW,
        environ={"NOTION_TOKEN": "secret", "NOTION_DATABASE_ID": "db-1"},
        results_fetcher=results,
        notion_client=notion,  # type: ignore[arg-type]
    )

    assert summary.enabled is True
    assert summary.written == 1
    assert summary.skipped_unsettled == 0
    database_id, properties = notion.created[0]
    assert database_id == "db-1"
    assert properties["Prediction"] == {"select": {"name": "Home Win"}}
    assert properties["Result"] == {"select": {"name": "Correct"}}
    assert properties["Home"] == {"rich_text": [{"text": {"content": "Borussia Dortmund"}}]}
    assert properties["Away"] == {"rich_text": [{"text": {"content": "SC Paderborn"}}]}


def test_skips_rows_that_already_exist(tmp_path: Path) -> None:
    existing = [
        {
            "properties": {
                "League": {"select": {"name": "Bundesliga"}},
                "Home": {"rich_text": [{"plain_text": "Borussia Dortmund"}]},
                "Away": {"rich_text": [{"plain_text": "SC Paderborn"}]},
                "Prediction": {"select": {"name": "Home Win"}},
            }
        }
    ]
    notion = FakeNotion(existing)
    summary = sync_notion_journal(
        write_log(tmp_path, record()),
        now_utc=NOW,
        environ={"NOTION_TOKEN": "secret", "NOTION_DATABASE_ID": "db-1"},
        results_fetcher=results,
        notion_client=notion,  # type: ignore[arg-type]
    )

    assert summary.written == 0
    assert summary.skipped_existing == 1
    assert notion.created == []


def test_skips_unsettled_matches(tmp_path: Path) -> None:
    notion = FakeNotion()

    def empty(code: str, date_from: date, date_to: date):
        return {"matches": []}

    summary = sync_notion_journal(
        write_log(tmp_path, record()),
        now_utc=NOW,
        environ={"NOTION_TOKEN": "secret", "NOTION_DATABASE_ID": "db-1"},
        results_fetcher=empty,
        notion_client=notion,  # type: ignore[arg-type]
    )

    assert summary.written == 0
    assert summary.skipped_unsettled == 1


def test_dry_run_does_not_create_pages(tmp_path: Path) -> None:
    notion = FakeNotion()
    summary = sync_notion_journal(
        write_log(tmp_path, record()),
        now_utc=NOW,
        environ={"NOTION_TOKEN": "secret", "NOTION_DATABASE_ID": "db-1"},
        results_fetcher=results,
        notion_client=notion,  # type: ignore[arg-type]
        dry_run=True,
    )

    assert summary.written == 1
    assert notion.created == []


def test_skips_provider_calls_when_nothing_is_pending(tmp_path: Path) -> None:
    existing = [
        {
            "properties": {
                "League": {"select": {"name": "Bundesliga"}},
                "Home": {"rich_text": [{"plain_text": "Borussia Dortmund"}]},
                "Away": {"rich_text": [{"plain_text": "SC Paderborn"}]},
                "Prediction": {"select": {"name": "Home Win"}},
            }
        }
    ]
    called: list[str] = []

    def fetcher(code: str, date_from: date, date_to: date):
        called.append(code)
        return {"matches": []}

    summary = sync_notion_journal(
        write_log(tmp_path, record()),
        now_utc=NOW,
        environ={"NOTION_TOKEN": "secret", "NOTION_DATABASE_ID": "db-1"},
        results_fetcher=fetcher,
        notion_client=FakeNotion(existing),  # type: ignore[arg-type]
    )

    assert summary.written == 0
    assert summary.skipped_existing == 1
    assert called == []


def test_ignores_future_kickoffs(tmp_path: Path) -> None:
    notion = FakeNotion()
    summary = sync_notion_journal(
        write_log(tmp_path, record(kickoff_utc="2026-09-30T13:30:00+00:00")),
        now_utc=NOW,
        environ={"NOTION_TOKEN": "secret", "NOTION_DATABASE_ID": "db-1"},
        results_fetcher=results,
        notion_client=notion,  # type: ignore[arg-type]
    )

    assert summary.records == 0
    assert summary.written == 0
