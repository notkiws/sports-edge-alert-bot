import pytest

from sports_edge.journal.notion import (
    build_journal_row,
    existing_row_keys,
    is_correct,
    journal_date,
    journal_league,
    journal_prediction,
    journal_team,
    notion_properties,
)

RECORD = {
    "competition": "Bundesliga",
    "kickoff_utc": "2026-09-12T13:30:00+00:00",
    "home_team": "Borussia Dortmund",
    "away_team": "SC Paderborn 07",
    "market": "1X2",
    "selection_en": "HOME",
    "selection_id": "TUAN RUMAH",
    "probability": 0.745,
    "grade": "C",
}


def test_journal_team_uses_known_alias() -> None:
    assert journal_team("Borussia Dortmund") == "Borussia Dortmund"
    assert journal_team("Manchester City FC") == "Man City"
    assert journal_team("FC Bayern München") == "Bayern"


def test_journal_team_falls_back_to_suffix_stripping() -> None:
    assert journal_team("Unmapped Town FC") == "Unmapped Town"
    assert journal_team("Unmapped United AFC") == "Unmapped United"


def test_journal_league_maps_provider_names() -> None:
    assert journal_league("Primera Division") == "La Liga"
    assert journal_league("UEFA Champions League") == "Champions League"
    assert journal_league("Premier League") == "Premier League"


def test_journal_prediction_supports_draw_and_totals() -> None:
    assert journal_prediction("1X2", "HOME") == "Home Win"
    assert journal_prediction("1X2", "DRAW") == "Draw"
    assert journal_prediction("TOTAL_2_5", "UNDER 2.5") == "Under 2.5"
    with pytest.raises(ValueError):
        journal_prediction("BTTS", "YES")


def test_is_correct_handles_results_and_totals() -> None:
    assert is_correct("1X2", "HOME", 2, 1)
    assert is_correct("1X2", "DRAW", 1, 1)
    assert is_correct("1X2", "AWAY", 0, 2)
    assert not is_correct("1X2", "HOME", 0, 2)
    assert is_correct("TOTAL_2_5", "OVER 2.5", 2, 1)
    assert is_correct("TOTAL_2_5", "UNDER 2.5", 1, 0)
    assert not is_correct("TOTAL_2_5", "UNDER 2.5", 3, 1)


def test_build_journal_row_uses_tracker_vocabulary() -> None:
    row = build_journal_row(RECORD, home_goals=3, away_goals=0)

    assert row.league == "Bundesliga"
    assert row.home == "Borussia Dortmund"
    assert row.away == "SC Paderborn"
    assert row.prediction == "Home Win"
    assert row.grade == "C"
    assert row.result == "Correct"
    assert row.kickoff_date == "2026-09-12"
    assert row.key == ("Bundesliga", "Borussia Dortmund", "SC Paderborn", "Home Win")


def test_build_journal_row_marks_incorrect() -> None:
    row = build_journal_row(RECORD, home_goals=0, away_goals=1)

    assert row.result == "Incorrect"


def test_notion_properties_match_existing_schema() -> None:
    row = build_journal_row(RECORD, home_goals=3, away_goals=0)
    properties = notion_properties(row)

    assert properties["Date"] == {"date": {"start": "2026-09-12"}}
    assert properties["League"] == {"select": {"name": "Bundesliga"}}
    assert properties["Home"] == {
        "rich_text": [{"text": {"content": "Borussia Dortmund"}}]
    }
    assert properties["Away"] == {"rich_text": [{"text": {"content": "SC Paderborn"}}]}
    assert properties["Prediction"] == {"select": {"name": "Home Win"}}
    assert properties["Grade"] == {"select": {"name": "C"}}
    assert properties["Result"] == {"select": {"name": "Correct"}}


def test_journal_date_uses_wib_calendar_boundary() -> None:
    assert journal_date("2026-11-29T19:00:00+00:00") == "2026-11-30"
    assert journal_date("2026-11-29T17:00:00+00:00") == "2026-11-30"
    assert journal_date("2026-11-29T14:30:00+00:00") == "2026-11-29"


def test_existing_row_keys_reads_stored_rows() -> None:
    rows = [
        {
            "properties": {
                "League": {"select": {"name": "Bundesliga"}},
                "Home": {"rich_text": [{"plain_text": "Borussia Dortmund"}]},
                "Away": {"rich_text": [{"plain_text": "SC Paderborn"}]},
                "Prediction": {"select": {"name": "Home Win"}},
            }
        },
        {
            "properties": {
                "League": {"select": {"name": "Bundesliga"}},
                "Home": {"rich_text": []},
                "Away": {"rich_text": [{"plain_text": "X"}]},
                "Prediction": {"select": None},
            }
        },
    ]

    assert existing_row_keys(rows) == {
        ("Bundesliga", "Borussia Dortmund", "SC Paderborn", "Home Win")
    }
