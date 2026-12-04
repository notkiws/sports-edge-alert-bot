"""Render experimental parlay analytics as a bilingual Telegram-safe message."""

from __future__ import annotations

from collections.abc import Sequence

from sports_edge.analytics.parlay import ParlayLeg, ParlayRecommendation

HEADER = (
    "🧪 PARLAY ANALYTICS — EXPERIMENTAL",
    "ANALISIS PARLAY — EKSPERIMENTAL",
)

DISCLAIMER = (
    "Adjusted by settled journal results. Odds were not evaluated.",
    "Disesuaikan dengan hasil jurnal. Odds tidak dievaluasi.",
)

_SELECTION_ID = {
    "HOME": "TUAN RUMAH",
    "DRAW": "SERI",
    "AWAY": "TANDANG",
    "OVER 2.5": "DI ATAS 2.5",
    "UNDER 2.5": "DI BAWAH 2.5",
}


def _selection_label(selection: str) -> str:
    return _SELECTION_ID.get(selection, selection)


def _render_leg(index: int, leg: ParlayLeg) -> list[str]:
    evidence = leg.evidence
    sample = f"n={evidence.total}" if evidence is not None and evidence.total else "n=0"
    return [
        f"{index}. {leg.league}",
        f"{leg.home} vs {leg.away}",
        f"{leg.market}: {leg.selection_en} / {_selection_label(leg.selection_en)}",
        f"Grade / Nilai: {leg.grade}",
        (
            f"Adjusted / Disesuaikan: {leg.adjusted_probability * 100:.1f}% "
            f"(model {leg.model_probability * 100:.1f}%, {sample})"
        ),
    ]


def _render_recommendation(recommendation: ParlayRecommendation) -> list[str]:
    lines = [f"━━ {len(recommendation.legs)} LEG ━━", ""]
    for index, leg in enumerate(recommendation.legs, start=1):
        lines.extend(_render_leg(index, leg))
        lines.append("")
    lines.append(f"Joint / Gabungan: {recommendation.joint_probability * 100:.1f}%")
    lines.append(f"Break-even odds / Odds impas: {recommendation.break_even_odds:.2f}")
    return lines


def render_parlay_report(
    recommendations: Sequence[ParlayRecommendation],
    *,
    minimum_legs: int,
) -> str:
    """Render the experimental analytics block, or an explicit empty notice."""

    lines = [HEADER[0], HEADER[1], "", DISCLAIMER[0], DISCLAIMER[1], ""]

    if not recommendations:
        lines.append(f"No combination with {minimum_legs}+ legs is available.")
        lines.append(f"Tidak ada kombinasi {minimum_legs}+ leg yang tersedia.")
        return "\n".join(lines).strip()

    for index, recommendation in enumerate(recommendations):
        if index:
            lines.append("")
        lines.extend(_render_recommendation(recommendation))

    return "\n".join(lines).strip()
