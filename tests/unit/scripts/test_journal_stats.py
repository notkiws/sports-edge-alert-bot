"""The shareable journal stats script must run from a plain CSV export."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "journal_stats.py"

CSV_BODY = """Date,League,Home,Away,Prediction,Grade,Result
2026-11-01,Bundesliga,Bayern,Dortmund,Over 2.5,A,Correct
2026-11-02,Bundesliga,Bayern,Dortmund,Over 2.5,A,Correct
2026-11-03,Bundesliga,Bayern,Dortmund,Over 2.5,A,Incorrect
2026-11-04,Champions League,Arsenal,Porto,Home Win,A,Correct
2026-11-05,Champions League,Arsenal,Porto,Home Win,B,Incorrect
2026-11-06,Eredivisie,Telstar,Groningen,Away Win,C,Incorrect
2026-11-07,Eredivisie,Telstar,Groningen,Over 2.5,C,Correct
2026-11-08,Serie A,Roma,Monza,Home Win,B,Correct
2026-11-09,Serie A,Roma,Monza,Over 2.5,A,Pending
2026-11-10,Serie A,Roma,Monza,Home Win,A,
"""


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def test_reports_settled_predictions_from_csv(tmp_path: Path) -> None:
    csv_path = tmp_path / "journal.csv"
    csv_path.write_text(CSV_BODY, encoding="utf-8")

    result = _run("--csv", str(csv_path))

    assert result.returncode == 0
    assert "Total settled   : 8" in result.stdout
    assert "Correct         : 5  (62.5%)" in result.stdout
    assert "Incorrect       : 3  (37.5%)" in result.stdout
    assert "PER GRADE" in result.stdout
    assert "75.0%" in result.stdout
    assert "sampel kecil" in result.stdout


def test_skips_rows_without_a_result(tmp_path: Path) -> None:
    csv_path = tmp_path / "journal.csv"
    csv_path.write_text(CSV_BODY, encoding="utf-8")

    result = _run("--csv", str(csv_path))

    assert "Pending" not in result.stdout
    assert "Total settled   : 8" in result.stdout


def test_export_requires_notion_mode(tmp_path: Path) -> None:
    csv_path = tmp_path / "journal.csv"
    csv_path.write_text(CSV_BODY, encoding="utf-8")

    result = _run("--csv", str(csv_path), "--export-csv", str(tmp_path / "out.csv"))

    assert result.returncode == 2
    assert "--export-csv hanya bisa dipakai bersama --notion" in result.stderr
