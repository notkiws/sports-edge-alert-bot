from datetime import UTC, datetime, timedelta

import pytest

from sports_edge.analytics.parlay import (
    CellEvidence,
    JournalEvidence,
    adjusted_probability,
    backed_club,
    build_recommendation,
    evidence_from_rows,
)
from sports_edge.reporting.telegram import FootballReportSelection


def selection(
    *,
    competition: str,
    home: str,
    away: str,
    market: str = "1X2",
    side: str = "HOME",
    probability: float = 0.65,
    grade: str = "A",
    offset_hours: int = 0,
) -> FootballReportSelection:
    return FootballReportSelection(
        competition=competition,
        kickoff_utc=datetime(2026, 12, 5, 14, tzinfo=UTC) + timedelta(hours=offset_hours),
        home_team=home,
        away_team=away,
        market=market,
        selection_en=side,
        selection_id="X",
        probability=probability,
        historical_hit_rate=0.7,
        historical_sample_size=300,
        grade=grade,
        reasoning_en="",
        reasoning_id="",
        warning_en="",
        warning_id="",
    )


def test_adjusted_probability_without_evidence_keeps_model_value() -> None:
    assert adjusted_probability(0.62, []) == 0.62
    assert adjusted_probability(0.62, [CellEvidence(correct=0, total=0)]) == 0.62


def test_adjusted_probability_shrinks_toward_realized_rate() -> None:
    blended = adjusted_probability(0.60, [CellEvidence(correct=38, total=50)])
    assert blended == pytest.approx((50 * 0.76 + 20 * 0.60) / 70)
    assert 0.60 < blended < 0.76


def test_small_samples_are_pulled_hard_toward_the_model() -> None:
    blended = adjusted_probability(0.62, [CellEvidence(correct=0, total=5)])
    assert 0.45 < blended < 0.55


def test_weak_club_and_grade_evidence_outrank_raw_model_probability() -> None:
    """A high model probability must not win when club and grade evidence is poor."""

    journal = JournalEvidence(
        cells={
            ("Bundesliga", "1X2"): CellEvidence(correct=11, total=17),
            ("Serie A", "1X2"): CellEvidence(correct=12, total=14),
        },
        grades={
            "A": CellEvidence(correct=95, total=135),
            "C": CellEvidence(correct=47, total=73),
        },
        clubs={
            "Bayern": CellEvidence(correct=4, total=9),
            "Monza": CellEvidence(correct=5, total=5),
        },
    )
    bayern = selection(
        competition="Bundesliga",
        home="FC Bayern München",
        away="SC Paderborn 07",
        probability=0.886,
        grade="C",
    )
    monza = selection(
        competition="Serie A",
        home="AC Monza",
        away="Como 1907",
        side="HOME",
        probability=0.667,
        grade="A",
        offset_hours=3,
    )

    result = build_recommendation([bayern, monza], journal, size=2)

    assert result is not None
    ordered = {leg.home: leg.adjusted_probability for leg in result.legs}
    assert ordered["AC Monza"] > ordered["FC Bayern München"]
    assert ordered["FC Bayern München"] < 0.72


def test_backed_club_uses_journal_spelling_and_radius() -> None:
    assert (
        backed_club(
            selection(competition="Bundesliga", home="FC Bayern München", away="X", side="HOME")
        )
        == "Bayern"
    )
    assert (
        backed_club(
            selection(competition="Bundesliga", home="X", away="FC Bayern München", side="AWAY")
        )
        == "Bayern"
    )
    assert (
        backed_club(
            selection(
                competition="Bundesliga",
                home="A",
                away="B",
                market="TOTAL_2_5",
                side="OVER 2.5",
            )
        )
        is None
    )


def test_recommendation_never_takes_two_legs_from_one_match() -> None:
    selections = [
        selection(competition="Bundesliga", home="A", away="B"),
        selection(
            competition="Bundesliga",
            home="A",
            away="B",
            market="TOTAL_2_5",
            side="OVER 2.5",
        ),
        selection(competition="Serie A", home="C", away="D"),
    ]

    assert build_recommendation(selections, JournalEvidence.empty(), size=3) is None


def test_recommendation_respects_one_leg_per_league() -> None:
    selections = [
        selection(competition="Bundesliga", home="A", away="B", probability=0.70),
        selection(competition="Bundesliga", home="C", away="D", probability=0.69, offset_hours=1),
        selection(competition="Serie A", home="E", away="F", probability=0.50, offset_hours=2),
    ]

    result = build_recommendation(selections, JournalEvidence.empty(), size=2)

    assert result is not None
    assert [leg.league for leg in result.legs] == ["Bundesliga", "Serie A"]


def test_joint_probability_and_break_even_odds() -> None:
    selections = [
        selection(competition="Bundesliga", home="A", away="B", probability=0.625),
        selection(competition="Serie A", home="C", away="D", probability=0.50, offset_hours=1),
        selection(competition="Eredivisie", home="E", away="F", probability=0.40, offset_hours=2),
    ]

    result = build_recommendation(selections, JournalEvidence.empty(), size=3)

    assert result is not None
    assert result.joint_probability == pytest.approx(0.625 * 0.50 * 0.40)
    assert result.break_even_odds == pytest.approx(1 / (0.625 * 0.50 * 0.40))


def test_recommendation_returns_none_when_not_enough_legs() -> None:
    selections = [selection(competition="Bundesliga", home="A", away="B")]
    assert build_recommendation(selections, JournalEvidence.empty(), size=3) is None


def test_rejects_parlay_sizes_below_two() -> None:
    with pytest.raises(ValueError):
        build_recommendation([], JournalEvidence.empty(), size=1)


def test_evidence_from_rows_builds_all_three_dimensions() -> None:
    rows = [
        {
            "league": "Bundesliga",
            "market": "1X2",
            "grade": "A",
            "backed_club": "Bayern",
            "correct": True,
        },
        {
            "league": "Bundesliga",
            "market": "1X2",
            "grade": "C",
            "backed_club": "Bayern",
            "correct": False,
        },
        {
            "league": "Bundesliga",
            "market": "TOTAL_2_5",
            "grade": "A",
            "backed_club": None,
            "correct": True,
        },
    ]

    evidence = evidence_from_rows(rows)

    assert evidence.cells[("Bundesliga", "1X2")] == CellEvidence(correct=1, total=2)
    assert evidence.cells[("Bundesliga", "TOTAL_2_5")] == CellEvidence(correct=1, total=1)
    assert evidence.grades["A"] == CellEvidence(correct=2, total=2)
    assert evidence.grades["C"] == CellEvidence(correct=0, total=1)
    assert evidence.clubs["Bayern"] == CellEvidence(correct=1, total=2)
