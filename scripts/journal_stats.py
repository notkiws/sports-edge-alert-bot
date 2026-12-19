#!/usr/bin/env python3
"""Statistik akurasi jurnal Sportsbet Alert Tracker.

Standalone: hanya pakai standard library, jadi bisa dibagikan sebagai satu file.
Dua mode input:

    python journal_stats.py --csv journal.csv      # dari export CSV (siap dibagi)
    python journal_stats.py --notion               # langsung dari Notion
    python journal_stats.py --notion --export-csv journal.csv

Mode Notion membaca NOTION_TOKEN dan NOTION_DATABASE_ID dari environment.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import sys
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

CSV_COLUMNS = ("Date", "League", "Home", "Away", "Prediction", "Grade", "Result")
NOTION_VERSION = "2022-06-28"
NOTION_BASE_URL = "https://api.notion.com/v1"
ONE_X_TWO = frozenset({"Home Win", "Away Win", "Draw"})
SMALL_SAMPLE = 20
MIN_TEST_SAMPLE = 10
MIN_LEAGUE_TEST_SAMPLE = 30
CLUB_MIN_SAMPLE = 3


@dataclass(frozen=True, slots=True)
class Prediction:
    """One settled journal entry."""

    date: str
    league: str
    home: str
    away: str
    prediction: str
    grade: str
    correct: bool

    @property
    def market(self) -> str:
        return "1X2" if self.prediction in ONE_X_TWO else "TOTAL_2_5"

    @property
    def backed_club(self) -> str:
        if self.prediction == "Home Win":
            return self.home
        if self.prediction == "Away Win":
            return self.away
        return ""


def wilson(correct: int, total: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score interval, so small samples look as uncertain as they are."""

    if total == 0:
        return (0.0, 0.0)
    p = correct / total
    denominator = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denominator
    margin = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denominator
    return (max(0.0, centre - margin), min(1.0, centre + margin))


def read_csv(path: Path) -> list[Prediction]:
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    predictions: list[Prediction] = []
    for row in rows:
        result = (row.get("Result") or "").strip()
        if result not in {"Correct", "Incorrect"}:
            continue
        predictions.append(
            Prediction(
                date=(row.get("Date") or "").strip(),
                league=(row.get("League") or "").strip() or "?",
                home=(row.get("Home") or "").strip(),
                away=(row.get("Away") or "").strip(),
                prediction=(row.get("Prediction") or "").strip() or "?",
                grade=(row.get("Grade") or "").strip() or "?",
                correct=result == "Correct",
            )
        )
    return predictions


def write_csv(path: Path, predictions: Sequence[Prediction]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(CSV_COLUMNS))
        writer.writeheader()
        for prediction in sorted(predictions, key=lambda item: item.date):
            writer.writerow(
                {
                    "Date": prediction.date,
                    "League": prediction.league,
                    "Home": prediction.home,
                    "Away": prediction.away,
                    "Prediction": prediction.prediction,
                    "Grade": prediction.grade,
                    "Result": "Correct" if prediction.correct else "Incorrect",
                }
            )


def _notion_post(path: str, token: str, payload: Mapping[str, Any]) -> Mapping[str, Any]:
    request = Request(
        f"{NOTION_BASE_URL}/{path}",
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Notion-Version": NOTION_VERSION,
            "Content-Type": "application/json",
        },
    )
    try:
        with urlopen(request, timeout=30) as response:
            body = json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        raise SystemExit(f"Notion request failed with HTTP {error.code}") from None
    except URLError:
        raise SystemExit("Notion network request failed") from None
    if not isinstance(body, dict):
        raise SystemExit("Notion returned an unexpected response")
    return body


def query_notion(database_id: str, token: str) -> list[Mapping[str, Any]]:
    rows: list[Mapping[str, Any]] = []
    cursor: str | None = None
    while True:
        payload: dict[str, Any] = {"page_size": 100}
        if cursor is not None:
            payload["start_cursor"] = cursor
        response = _notion_post(f"databases/{database_id}/query", token, payload)
        results = response.get("results")
        if not isinstance(results, list):
            raise SystemExit("Notion query did not return results")
        rows.extend(item for item in results if isinstance(item, Mapping))
        if not response.get("has_more"):
            return rows
        next_cursor = response.get("next_cursor")
        if not isinstance(next_cursor, str):
            raise SystemExit("Notion query returned an invalid cursor")
        cursor = next_cursor


def _select(properties: Mapping[str, Any], name: str) -> str:
    prop = properties.get(name) or {}
    value = prop.get("select") or {}
    return str(value.get("name") or "").strip()


def _rich_text(properties: Mapping[str, Any], name: str) -> str:
    prop = properties.get(name) or {}
    parts = prop.get("rich_text") or []
    return "".join(str(part.get("plain_text", "")) for part in parts).strip()


def _date(properties: Mapping[str, Any], name: str) -> str:
    prop = properties.get(name) or {}
    value = prop.get("date") or {}
    return str(value.get("start") or "")[:10]


def predictions_from_notion_rows(rows: Iterable[Mapping[str, Any]]) -> list[Prediction]:
    predictions: list[Prediction] = []
    for row in rows:
        properties = row.get("properties") or {}
        result = _select(properties, "Result")
        if result not in {"Correct", "Incorrect"}:
            continue
        predictions.append(
            Prediction(
                date=_date(properties, "Date"),
                league=_select(properties, "League") or "?",
                home=_rich_text(properties, "Home"),
                away=_rich_text(properties, "Away"),
                prediction=_select(properties, "Prediction") or "?",
                grade=_select(properties, "Grade") or "?",
                correct=result == "Correct",
            )
        )
    return predictions


def summarize(predictions: Sequence[Prediction]) -> None:
    total = len(predictions)
    if total == 0:
        print("Tidak ada prediksi yang sudah settled.")
        return
    correct = sum(1 for item in predictions if item.correct)
    low, high = wilson(correct, total)
    dates = sorted(item.date for item in predictions if item.date)
    print("RINGKASAN / SUMMARY")
    print(f"  Total settled   : {total}")
    print(f"  Correct         : {correct}  ({correct / total * 100:.1f}%)")
    print(f"  Incorrect       : {total - correct}  ({(total - correct) / total * 100:.1f}%)")
    print(f"  95% CI          : {low * 100:.1f}% - {high * 100:.1f}%")
    if dates:
        print(f"  Rentang tanggal : {dates[0]} -> {dates[-1]}")


def breakdown(
    title: str,
    predictions: Sequence[Prediction],
    key: Callable[[Prediction], str],
    min_sample: int,
) -> None:
    buckets: dict[str, list[Prediction]] = defaultdict(list)
    for prediction in predictions:
        label = key(prediction) or "?"
        if label.strip():
            buckets[label].append(prediction)

    rows = [
        (label, items)
        for label, items in buckets.items()
        if len(items) >= min_sample and _is_meaningful(label)
    ]
    if not rows:
        return
    rows.sort(key=lambda pair: (-len(pair[1]), pair[0]))

    print()
    print(title)
    print(f"{'Kelompok':<28}{'n':>5}{'ok':>5}{'bad':>5}{'rate':>9}{'95% CI':>16}   catatan")
    print("-" * 78)
    for label, items in rows:
        total = len(items)
        hits = sum(1 for item in items if item.correct)
        low, high = wilson(hits, total)
        note = "sampel kecil" if total < SMALL_SAMPLE else ""
        print(
            f"{label[:27]:<28}{total:>5}{hits:>5}{total - hits:>5}"
            f"{hits / total * 100:>8.1f}%{low * 100:>8.1f}-{high * 100:<7.1f}   {note}"
        )


def _is_meaningful(label: str) -> bool:
    return bool(label) and label != "?"


def compare(label: str, hits_a: int, total_a: int, hits_b: int, total_b: int) -> str:
    """Two-proportion z-test, so a gap can be called real or just noise."""

    if total_a == 0 or total_b == 0:
        return f"{label:<40} (data kurang)"
    rate_a = hits_a / total_a
    rate_b = hits_b / total_b
    pooled = (hits_a + hits_b) / (total_a + total_b)
    standard_error = math.sqrt(pooled * (1 - pooled) * (1 / total_a + 1 / total_b))
    if standard_error == 0:
        return f"{label:<40} (data kurang)"
    z_score = (rate_a - rate_b) / standard_error
    p_value = math.erfc(abs(z_score) / math.sqrt(2))
    verdict = "SIGNIFIKAN" if p_value < 0.05 else "tidak signifikan"
    return (
        f"{label:<40} {rate_a * 100:>6.1f}% vs {rate_b * 100:>6.1f}%  "
        f"selisih {abs(rate_a - rate_b) * 100:>5.1f}pp  p={p_value:.3f}  {verdict}"
    )


def _counts(
    predictions: Sequence[Prediction],
    predicate: Callable[[Prediction], bool],
) -> tuple[int, int]:
    subset = [item for item in predictions if predicate(item)]
    return sum(1 for item in subset if item.correct), len(subset)


def significance(predictions: Sequence[Prediction]) -> None:
    total = len(predictions)
    if total == 0:
        return
    correct_total = sum(1 for item in predictions if item.correct)

    lines: list[str] = []
    for label, predicate in (
        ("Away Win vs sisanya", lambda item: item.prediction == "Away Win"),
        ("Home Win vs sisanya", lambda item: item.prediction == "Home Win"),
        ("Draw vs sisanya", lambda item: item.prediction == "Draw"),
        ("Total 2.5 vs 1X2", lambda item: item.market == "TOTAL_2_5"),
    ):
        hits, count = _counts(predictions, predicate)
        if count >= MIN_TEST_SAMPLE and total - count >= MIN_TEST_SAMPLE:
            lines.append(compare(label, hits, count, correct_total - hits, total - count))

    for league in sorted({item.league for item in predictions}):
        hits, count = _counts(predictions, lambda item, lg=league: item.league == lg)
        if count >= MIN_LEAGUE_TEST_SAMPLE and total - count >= MIN_LEAGUE_TEST_SAMPLE:
            lines.append(
                compare(
                    f"{league} vs sisa jurnal",
                    hits,
                    count,
                    correct_total - hits,
                    total - count,
                )
            )

    print()
    print("UJI SIGNIFIKANSI / SIGNIFICANCE")
    print("-" * 78)
    if not lines:
        print("  Sampel tiap kelompok belum cukup untuk diuji.")
        return
    for line in lines:
        print(line)
    print()
    print("  Catatan: makin banyak uji, makin besar peluang hasil kebetulan.")
    print("  Anggap p < 0.05 sebagai sinyal untuk dipantau, bukan bukti final.")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Statistik akurasi jurnal Sportsbet Alert Tracker.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--csv", type=Path, metavar="FILE", help="baca export CSV jurnal")
    source.add_argument("--notion", action="store_true", help="query Notion langsung")
    parser.add_argument(
        "--export-csv",
        type=Path,
        metavar="FILE",
        help="tulis jurnal ke CSV (butuh --notion)",
    )
    parser.add_argument("--since", metavar="YYYY-MM-DD", help="hanya tanggal >= ini")
    parser.add_argument(
        "--min-sample",
        type=int,
        default=1,
        metavar="N",
        help="sembunyikan kelompok dengan sampel < N",
    )
    arguments = parser.parse_args(argv)

    if arguments.export_csv is not None and not arguments.notion:
        parser.error("--export-csv hanya bisa dipakai bersama --notion")

    if arguments.notion:
        token = os.environ.get("NOTION_TOKEN", "")
        database_id = os.environ.get("NOTION_DATABASE_ID", "")
        if not token or not database_id:
            raise SystemExit(
                "NOTION_TOKEN dan NOTION_DATABASE_ID harus diset untuk mode --notion"
            )
        raw_rows = query_notion(database_id, token)
        predictions = predictions_from_notion_rows(raw_rows)
    else:
        if not arguments.csv.exists():
            raise SystemExit(f"File CSV tidak ditemukan: {arguments.csv}")
        predictions = read_csv(arguments.csv)

    if arguments.since:
        predictions = [item for item in predictions if item.date >= arguments.since]

    if not predictions:
        print("Tidak ada prediksi yang sudah settled.", file=sys.stderr)
        return 1

    summarize(predictions)
    breakdown("PER GRADE", predictions, lambda item: item.grade, arguments.min_sample)
    breakdown("PER LIGA", predictions, lambda item: item.league, arguments.min_sample)
    breakdown("PER MARKET", predictions, lambda item: item.market, arguments.min_sample)
    breakdown(
        "PER TIPE PREDIKSI",
        predictions,
        lambda item: item.prediction,
        arguments.min_sample,
    )
    breakdown(
        "PER LIGA x MARKET",
        predictions,
        lambda item: f"{item.league} / {item.market}",
        arguments.min_sample,
    )
    breakdown(
        "PER KLUB YANG DI-BACK (1X2)",
        [item for item in predictions if item.backed_club],
        lambda item: item.backed_club,
        max(arguments.min_sample, CLUB_MIN_SAMPLE),
    )
    significance(predictions)

    if arguments.export_csv is not None:
        write_csv(arguments.export_csv, predictions)
        print()
        print(f"CSV ditulis ke {arguments.export_csv}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
