from datetime import UTC, datetime

from sports_edge.analytics.parlay import (
    CellEvidence,
    ParlayLeg,
    ParlayRecommendation,
)
from sports_edge.reporting.parlay import render_parlay_report


def leg(
    *,
    league: str = "Bundesliga",
    home: str = "Bayer 04 Leverkusen",
    away: str = "Borussia Mönchengladbach",
    market: str = "TOTAL_2_5",
    side: str = "OVER 2.5",
    grade: str = "A",
    model: float = 0.626,
    adjusted: float = 0.716,
    evidence: CellEvidence | None = None,
) -> ParlayLeg:
    return ParlayLeg(
        league=league,
        home=home,
        away=away,
        kickoff_utc=datetime(2026, 12, 5, 14, 30, tzinfo=UTC),
        market=market,
        selection_en=side,
        grade=grade,
        model_probability=model,
        adjusted_probability=adjusted,
        evidence=evidence or CellEvidence(correct=29, total=38),
    )


def recommendation(size: int, joint: float) -> ParlayRecommendation:
    return ParlayRecommendation(
        legs=tuple(leg(league=f"League {index}") for index in range(1, size + 1)),
        joint_probability=joint,
    )


def test_report_marks_the_block_as_experimental_and_odds_free() -> None:
    text = render_parlay_report([recommendation(3, 0.259)], minimum_legs=3)

    assert "PARLAY ANALYTICS — EXPERIMENTAL" in text
    assert "ANALISIS PARLAY — EKSPERIMENTAL" in text
    assert "Odds were not evaluated." in text
    assert "Odds tidak dievaluasi." in text


def test_report_renders_legs_with_adjusted_probability_and_sample() -> None:
    text = render_parlay_report([recommendation(3, 0.259)], minimum_legs=3)

    assert "━━ 3 LEG ━━" in text
    assert "TOTAL_2_5: OVER 2.5 / DI ATAS 2.5" in text
    assert "Adjusted / Disesuaikan: 71.6%" in text
    assert "model 62.6%, n=38" in text
    assert "Joint / Gabungan: 25.9%" in text
    assert "Break-even odds / Odds impas: 3.86" in text


def test_report_renders_home_win_selection_bilingually() -> None:
    single = ParlayRecommendation(
        legs=(
            leg(league="Serie A", market="1X2", side="HOME", model=0.66, adjusted=0.67),
            leg(league="Eredivisie", home="A", away="B"),
            leg(league="Premier League", home="C", away="D"),
        ),
        joint_probability=0.30,
    )

    text = render_parlay_report([single], minimum_legs=3)

    assert "1X2: HOME / TUAN RUMAH" in text


def test_report_is_explicit_when_no_combination_exists() -> None:
    text = render_parlay_report([], minimum_legs=4)

    assert "No combination with 4+ legs is available." in text
    assert "Tidak ada kombinasi 4+ leg yang tersedia." in text
    assert "PARLAY ANALYTICS — EXPERIMENTAL" in text


def test_report_renders_multiple_sizes_separately() -> None:
    text = render_parlay_report(
        [recommendation(3, 0.259), recommendation(4, 0.157)], minimum_legs=3
    )

    assert "━━ 3 LEG ━━" in text
    assert "━━ 4 LEG ━━" in text


def test_report_has_no_stake_or_return_claims() -> None:
    text = render_parlay_report([recommendation(3, 0.259)], minimum_legs=3)
    lowered = text.lower()

    for forbidden in ("stake", "roi", "profit", "value bet", "expected value", "modal"):
        assert forbidden not in lowered
