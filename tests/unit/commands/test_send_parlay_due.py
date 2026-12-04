import json
from datetime import UTC, datetime
from pathlib import Path

from sports_edge.analytics.journal import market_of_prediction, records_from_rows
from sports_edge.analytics.parlay import CellEvidence, JournalEvidence
from sports_edge.commands.send_parlay_due import send_parlay_due

# Earliest kickoff 14:00 UTC -> due window opens 11:00 UTC


def selection_record(
    *,
    competition: str,
    home: str,
    away: str,
    probability: float,
    hour: int = 14,
) -> dict[str, object]:
    return {
        "competition": competition,
        "kickoff_utc": f"2026-12-05T{hour:02d}:00:00+00:00",
        "home_team": home,
        "away_team": away,
        "market": "1X2",
        "selection_en": "HOME",
        "selection_id": "TUAN RUMAH",
        "probability": probability,
        "historical_hit_rate": 0.71,
        "historical_sample_size": 296,
        "grade": "A",
        "reasoning_en": "",
        "reasoning_id": "",
        "warning_en": "",
        "warning_id": "",
    }


def write_source(tmp_path: Path, records: list[dict[str, object]]) -> Path:
    path = tmp_path / "selections.json"
    path.write_text(json.dumps({"football": records}), encoding="utf-8")
    return path


class FakeTransport:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    def __call__(self, url, payload):
        self.calls.append({"url": url, "payload": dict(payload)})
        return {"ok": True, "result": {"message_id": len(self.calls)}}


def three_leg_records() -> list[dict[str, object]]:
    return [
        selection_record(
            competition="Bundesliga", home="Leverkusen", away="Gladbach", probability=0.626
        ),
        selection_record(
            competition="Serie A", home="Monza", away="Como", probability=0.667, hour=15
        ),
        selection_record(
            competition="Eredivisie", home="Telstar", away="Groningen", probability=0.620,
            hour=16,
        ),
    ]


def evidence() -> JournalEvidence:
    return JournalEvidence(
        cells={
            ("Bundesliga", "1X2"): CellEvidence(correct=29, total=38),
            ("Serie A", "1X2"): CellEvidence(correct=12, total=14),
            ("Eredivisie", "1X2"): CellEvidence(correct=9, total=20),
        },
        grades={},
        clubs={},
    )


def test_sending_is_disabled_by_default(tmp_path: Path) -> None:
    from sports_edge.delivery.telegram import TelegramBotClient

    transport = FakeTransport()
    client = TelegramBotClient(token="t", transport=transport)

    result = send_parlay_due(
        write_source(tmp_path, three_leg_records()),
        tmp_path / "state.jsonl",
        now_utc=datetime(2026, 12, 5, 11, 5, tzinfo=UTC),
        environ={},
        evidence_fetcher=evidence,
        client=client,
        chat_id="123",
    )

    assert result.enabled is False
    assert result.sent == 0
    assert transport.calls == []


def test_nothing_is_sent_outside_the_due_window(tmp_path: Path) -> None:
    from sports_edge.delivery.telegram import TelegramBotClient

    transport = FakeTransport()
    client = TelegramBotClient(token="t", transport=transport)

    result = send_parlay_due(
        write_source(tmp_path, three_leg_records()),
        tmp_path / "state.jsonl",
        now_utc=datetime(2026, 12, 5, 9, 0, tzinfo=UTC),
        environ={"TELEGRAM_SENDING_ENABLED": "true", "TELEGRAM_BOT_TOKEN": "t"},
        evidence_fetcher=evidence,
        client=client,
        chat_id="123",
    )

    assert result.due == 0
    assert result.sent == 0
    assert transport.calls == []


def test_sends_one_analytics_block_inside_the_due_window(tmp_path: Path) -> None:
    from sports_edge.delivery.telegram import TelegramBotClient

    transport = FakeTransport()
    client = TelegramBotClient(token="t", transport=transport)

    result = send_parlay_due(
        write_source(tmp_path, three_leg_records()),
        tmp_path / "state.jsonl",
        now_utc=datetime(2026, 12, 5, 11, 5, tzinfo=UTC),
        environ={"TELEGRAM_SENDING_ENABLED": "true", "TELEGRAM_BOT_TOKEN": "t"},
        evidence_fetcher=evidence,
        client=client,
        chat_id="123",
    )

    assert result.due == 1
    assert result.sent == 1
    text = str(transport.calls[0]["payload"]["text"])
    assert "PARLAY ANALYTICS — EXPERIMENTAL" in text
    assert "━━ 3 LEG ━━" in text
    assert "Joint / Gabungan" in text


def test_second_run_same_day_is_deduplicated(tmp_path: Path) -> None:
    from sports_edge.delivery.telegram import TelegramBotClient

    transport = FakeTransport()
    client = TelegramBotClient(token="t", transport=transport)
    source = write_source(tmp_path, three_leg_records())
    state = tmp_path / "state.jsonl"
    environ = {"TELEGRAM_SENDING_ENABLED": "true", "TELEGRAM_BOT_TOKEN": "t"}

    first = send_parlay_due(
        source,
        state,
        now_utc=datetime(2026, 12, 5, 11, 5, tzinfo=UTC),
        environ=environ,
        evidence_fetcher=evidence,
        client=client,
        chat_id="123",
    )
    second = send_parlay_due(
        source,
        state,
        now_utc=datetime(2026, 12, 5, 11, 10, tzinfo=UTC),
        environ=environ,
        evidence_fetcher=evidence,
        client=client,
        chat_id="123",
    )

    assert first.sent == 1
    assert second.sent == 0
    assert second.duplicates == 1
    assert len(transport.calls) == 1


def test_reports_empty_state_when_fewer_than_three_matches(tmp_path: Path) -> None:
    from sports_edge.delivery.telegram import TelegramBotClient

    transport = FakeTransport()
    client = TelegramBotClient(token="t", transport=transport)
    records = three_leg_records()[:2]

    result = send_parlay_due(
        write_source(tmp_path, records),
        tmp_path / "state.jsonl",
        now_utc=datetime(2026, 12, 5, 11, 5, tzinfo=UTC),
        environ={"TELEGRAM_SENDING_ENABLED": "true", "TELEGRAM_BOT_TOKEN": "t"},
        evidence_fetcher=evidence,
        client=client,
        chat_id="123",
    )

    assert result.sent == 1
    text = str(transport.calls[0]["payload"]["text"])
    assert "No combination with 3+ legs is available." in text


def test_journal_rows_map_predictions_to_markets() -> None:
    assert market_of_prediction("Home Win") == "1X2"
    assert market_of_prediction("Draw") == "1X2"
    assert market_of_prediction("Over 2.5") == "TOTAL_2_5"
    assert market_of_prediction("Unknown") is None


def test_records_from_rows_skips_unsettled_rows() -> None:
    rows = [
        {
            "properties": {
                "League": {"select": {"name": "Bundesliga"}},
                "Prediction": {"select": {"name": "Over 2.5"}},
                "Grade": {"select": {"name": "A"}},
                "Home": {"rich_text": [{"plain_text": "A"}]},
                "Away": {"rich_text": [{"plain_text": "B"}]},
                "Result": {"select": {"name": "Correct"}},
            }
        },
        {
            "properties": {
                "League": {"select": {"name": "Bundesliga"}},
                "Prediction": {"select": {"name": "Home Win"}},
                "Result": {"select": None},
            }
        },
    ]

    records = records_from_rows(rows)

    assert records == [
        {
            "league": "Bundesliga",
            "market": "TOTAL_2_5",
            "grade": "A",
            "backed_club": None,
            "correct": True,
        }
    ]


def test_records_from_rows_records_the_backed_club() -> None:
    rows = [
        {
            "properties": {
                "League": {"select": {"name": "Bundesliga"}},
                "Prediction": {"select": {"name": "Home Win"}},
                "Grade": {"select": {"name": "A"}},
                "Home": {"rich_text": [{"plain_text": "Bayern"}]},
                "Away": {"rich_text": [{"plain_text": "Köln"}]},
                "Result": {"select": {"name": "Incorrect"}},
            }
        }
    ]

    records = records_from_rows(rows)

    assert records[0]["backed_club"] == "Bayern"
    assert records[0]["market"] == "1X2"
