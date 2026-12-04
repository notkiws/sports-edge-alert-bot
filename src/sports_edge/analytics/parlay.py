"""Build experimental parlay suggestions from journal-observed performance.

Three evidence dimensions are shrunk into the model probability, each weighted by its
own sample size: the league+market cell, the data-quality grade, and — for 1X2 legs
only — the record of the club actually being backed. No odds are consulted anywhere.

Shrinking is what keeps a 0/3 or 5/7 club from dominating the ranking: small samples
barely move the estimate, large samples move it a lot.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from math import prod
from typing import TypeVar

from sports_edge.journal.notion import journal_league, journal_team
from sports_edge.reporting.telegram import FootballReportSelection

SHRINKAGE_K = 20.0
RESULT_MARKETS = frozenset({"HOME", "AWAY"})

_Key = TypeVar("_Key")


@dataclass(frozen=True, slots=True)
class CellEvidence:
    """Settled outcomes observed for one slice of the journal."""

    correct: int
    total: int

    @property
    def hit_rate(self) -> float:
        return self.correct / self.total if self.total else 0.0


@dataclass(frozen=True, slots=True)
class JournalEvidence:
    """Observed performance keyed by league+market, grade, and backed club."""

    cells: Mapping[tuple[str, str], CellEvidence]
    grades: Mapping[str, CellEvidence]
    clubs: Mapping[str, CellEvidence]

    @classmethod
    def empty(cls) -> JournalEvidence:
        return cls(cells={}, grades={}, clubs={})


@dataclass(frozen=True, slots=True)
class ParlayLeg:
    league: str
    home: str
    away: str
    kickoff_utc: datetime
    market: str
    selection_en: str
    grade: str
    model_probability: float
    adjusted_probability: float
    evidence: CellEvidence | None

    @property
    def fixture(self) -> str:
        return f"{self.home} vs {self.away}"


@dataclass(frozen=True, slots=True)
class ParlayRecommendation:
    legs: tuple[ParlayLeg, ...]
    joint_probability: float

    @property
    def break_even_odds(self) -> float:
        return 1.0 / self.joint_probability if self.joint_probability else float("inf")


def adjusted_probability(
    model_probability: float,
    evidences: Sequence[CellEvidence],
    *,
    shrinkage: float = SHRINKAGE_K,
) -> float:
    """Shrink the model probability toward each observed rate, widest sample first."""

    estimate = model_probability
    for evidence in sorted(evidences, key=lambda item: item.total):
        if evidence.total <= 0:
            continue
        realized = evidence.correct / evidence.total
        estimate = (
            evidence.total * realized + shrinkage * estimate
        ) / (evidence.total + shrinkage)
    return estimate


def backed_club(selection: FootballReportSelection) -> str | None:
    """The club a 1X2 leg actually backs, in journal spelling."""

    if selection.market != "1X2" or selection.selection_en not in RESULT_MARKETS:
        return None
    raw = selection.home_team if selection.selection_en == "HOME" else selection.away_team
    return journal_team(raw)


def evidences_for(
    selection: FootballReportSelection,
    journal: JournalEvidence,
) -> tuple[CellEvidence, ...]:
    found: list[CellEvidence] = []
    cell = journal.cells.get((journal_league(selection.competition), selection.market))
    if cell is not None:
        found.append(cell)
    grade = journal.grades.get(selection.grade)
    if grade is not None:
        found.append(grade)
    club = backed_club(selection)
    if club is not None:
        club_evidence = journal.clubs.get(club)
        if club_evidence is not None:
            found.append(club_evidence)
    return tuple(found)


def build_legs(
    selections: Iterable[FootballReportSelection],
    journal: JournalEvidence,
    *,
    shrinkage: float = SHRINKAGE_K,
) -> tuple[ParlayLeg, ...]:
    legs: list[ParlayLeg] = []
    for selection in selections:
        cell = journal.cells.get((journal_league(selection.competition), selection.market))
        legs.append(
            ParlayLeg(
                league=journal_league(selection.competition),
                home=selection.home_team,
                away=selection.away_team,
                kickoff_utc=selection.kickoff_utc,
                market=selection.market,
                selection_en=selection.selection_en,
                grade=selection.grade,
                model_probability=selection.probability,
                adjusted_probability=adjusted_probability(
                    selection.probability,
                    evidences_for(selection, journal),
                    shrinkage=shrinkage,
                ),
                evidence=cell,
            )
        )
    return tuple(legs)


def build_recommendation(
    selections: Iterable[FootballReportSelection],
    journal: JournalEvidence,
    *,
    size: int,
    shrinkage: float = SHRINKAGE_K,
    max_per_league: int = 1,
) -> ParlayRecommendation | None:
    """Greedily take the highest adjusted legs, one per match and league."""

    if size < 2:
        raise ValueError("parlay size must be at least 2")

    ordered = sorted(
        build_legs(selections, journal, shrinkage=shrinkage),
        key=lambda leg: (-leg.adjusted_probability, leg.league, leg.home),
    )

    chosen: list[ParlayLeg] = []
    seen_matches: set[tuple[str, str, datetime]] = set()
    league_counts: dict[str, int] = {}
    for leg in ordered:
        match_key = (leg.home, leg.away, leg.kickoff_utc)
        if match_key in seen_matches:
            continue
        if league_counts.get(leg.league, 0) >= max_per_league:
            continue
        chosen.append(leg)
        seen_matches.add(match_key)
        league_counts[leg.league] = league_counts.get(leg.league, 0) + 1
        if len(chosen) == size:
            break

    if len(chosen) < size:
        return None

    return ParlayRecommendation(
        legs=tuple(chosen),
        joint_probability=prod(leg.adjusted_probability for leg in chosen),
    )


def _tally(store: dict[_Key, list[int]], key: _Key, correct: bool) -> None:
    bucket = store.setdefault(key, [0, 0])
    bucket[0] += int(correct)
    bucket[1] += 1


def _freeze(store: dict[_Key, list[int]]) -> dict[_Key, CellEvidence]:
    return {
        key: CellEvidence(correct=value[0], total=value[1])
        for key, value in store.items()
    }


def evidence_from_rows(rows: Iterable[Mapping[str, object]]) -> JournalEvidence:
    """Aggregate settled journal rows into the three evidence dimensions."""

    cells: dict[tuple[str, str], list[int]] = {}
    grades: dict[str, list[int]] = {}
    clubs: dict[str, list[int]] = {}

    for row in rows:
        correct = bool(row["correct"])
        _tally(cells, (str(row["league"]), str(row["market"])), correct)
        grade = str(row.get("grade") or "")
        if grade:
            _tally(grades, grade, correct)
        club = row.get("backed_club")
        if isinstance(club, str) and club:
            _tally(clubs, club, correct)

    return JournalEvidence(
        cells=_freeze(cells),
        grades=_freeze(grades),
        clubs=_freeze(clubs),
    )
