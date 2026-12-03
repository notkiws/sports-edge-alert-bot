"""Map sent football selections into the Notion journal's display vocabulary."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

_WIB = ZoneInfo("Asia/Jakarta")

JOURNAL_LEAGUE_NAMES = {
    "Premier League": "Premier League",
    "Primera Division": "La Liga",
    "Serie A": "Serie A",
    "Eredivisie": "Eredivisie",
    "UEFA Champions League": "Champions League",
    "Bundesliga": "Bundesliga",
    "Ligue 1": "Ligue 1",
}

COMPETITION_CODES = {
    "Premier League": "PL",
    "Primera Division": "PD",
    "Serie A": "SA",
    "Eredivisie": "DED",
    "UEFA Champions League": "CL",
    "Bundesliga": "BL1",
    "Ligue 1": "FL1",
}

JOURNAL_PREDICTIONS = {
    ("1X2", "HOME"): "Home Win",
    ("1X2", "AWAY"): "Away Win",
    ("1X2", "DRAW"): "Draw",
    ("TOTAL_2_5", "OVER 2.5"): "Over 2.5",
    ("TOTAL_2_5", "UNDER 2.5"): "Under 2.5",
}

JOURNAL_TEAM_NAMES = {
    "1. FC Köln": "Köln",
    "1. FC Union Berlin": "Union Berlin",
    "1. FSV Mainz 05": "Mainz 05",
    "AC Monza": "Monza",
    "ADO Den Haag": "ADO Den Haag",
    "AFC Ajax": "Ajax",
    "AS Monaco FC": "AS Monaco",
    "AS Roma": "Roma",
    "AZ": "AZ",
    "Arsenal FC": "Arsenal",
    "Aston Villa FC": "Aston Villa",
    "Atalanta BC": "Atalanta",
    "Bayer 04 Leverkusen": "Bayer Leverkusen",
    "Bologna FC 1909": "Bologna",
    "Borussia Dortmund": "Borussia Dortmund",
    "Borussia Mönchengladbach": "Borussia Mönchengladbach",
    "Cagliari Calcio": "Cagliari",
    "Chelsea FC": "Chelsea",
    "Club Atlético de Madrid": "Atletico Madrid",
    "Club Brugge KV": "Club Brugge",
    "Como 1907": "Como 1907",
    "Coventry City FC": "Coventry City",
    "ES Troyes AC": "Troyes",
    "Eintracht Frankfurt": "Frankfurt",
    "Everton FC": "Everton",
    "FC Augsburg": "Augsburg",
    "FC Barcelona": "Barcelona",
    "FC Bayern München": "Bayern",
    "FC Groningen": "Groningen",
    "FC Internazionale Milano": "Inter Milan",
    "FC Porto": "Porto",
    "FC Schalke 04": "Schalke 04",
    "FC Twente '65": "Twente",
    "FC Utrecht": "FC Utrecht",
    "FK Bodø/Glimt": "Bodo Glimt",
    "FK Shakhtar Donetsk": "Shakhtar Donetsk",
    "Fenerbahçe SK": "Fenerbahce",
    "Feyenoord Rotterdam": "Feyenoord",
    "Fortuna Sittard": "Fortuna Sittard",
    "Frosinone Calcio": "Frosinone",
    "Galatasaray SK": "Galatasaray",
    "Genoa CFC": "Genoa",
    "Getafe CF": "Getafe",
    "Go Ahead Eagles": "Go Ahead Eagles",
    "Hamburger SV": "Hamburger SV",
    "Hull City AFC": "Hull City",
    "Ipswich Town FC": "Ipswich Town",
    "LASK Linz": "LASK Linz",
    "Leeds United FC": "Leeds United",
    "Lille OSC": "Lille",
    "Liverpool FC": "Liverpool",
    "Manchester City FC": "Man City",
    "Manchester United FC": "Man United",
    "Málaga CF": "Malaga",
    "NEC": "NEC",
    "Newcastle United FC": "Newcastle",
    "Nottingham Forest FC": "Nottingham Forest",
    "Olympique Lyonnais": "Lyon",
    "Olympique de Marseille": "Marseille",
    "PAE AEK": "AEK Athens",
    "PEC Zwolle": "PEC Zwolle",
    "PSV": "PSV",
    "Paris FC": "Paris FC",
    "Paris Saint-Germain FC": "Paris Saint-Germain",
    "Parma Calcio 1913": "Parma",
    "RB Leipzig": "RB Leipzig",
    "RC Celta de Vigo": "Celta Vigo",
    "RC Deportivo La Coruña": "Deportivo La Coruna",
    "RC Strasbourg Alsace": "Strasbourg",
    "Racing Club de Lens": "Lens",
    "Rayo Vallecano de Madrid": "Rayo Vallecano",
    "Real Betis Balompié": "Real Betis",
    "Real Madrid CF": "Real Madrid",
    "Real Racing Club de Santander": "Racing Santander",
    "SBV Excelsior": "Excelsior",
    "SC Cambuur-Leeuwarden": "SC Cambuur",
    "SC Freiburg": "Freiburg",
    "SC Heerenveen": "Heerenveen",
    "SC Paderborn 07": "SC Paderborn",
    "SK Slavia Praha": "Slavia Praha",
    "SS Lazio": "Lazio",
    "SSC Napoli": "Napoli",
    "SV 07 Elversberg": "Elversberg",
    "SV Werder Bremen": "Werder Bremen",
    "Sparta Rotterdam": "Sparta Rotterdam",
    "Sporting Clube de Portugal": "Sporting CP",
    "Stade Brestois 29": "Stade Brestois",
    "Stade Rennais FC 1901": "Stade Rennais",
    "TSG 1899 Hoffenheim": "Hoffenheim",
    "Telstar 1963": "Telstar 1963",
    "Torino FC": "Torino",
    "Venezia FC": "Venezia",
    "VfB Stuttgart": "Stuttgart",
    "Viking FK": "Viking",
    "Villarreal CF": "Villarreal",
    "Willem II Tilburg": "Willem II",
    "ŠK Slovan Bratislava": "Slovan Bratislava",
}

_TEAM_SUFFIXES = (
    " FC",
    " AFC",
    " CF",
    " AC",
    " SK",
    " BC",
    " CFC",
    " KV",
    " SC",
    " SV",
)


@dataclass(frozen=True, slots=True)
class JournalRow:
    """One journal entry in the tracker's existing display vocabulary."""

    league: str
    home: str
    away: str
    prediction: str
    grade: str
    result: str
    kickoff_date: str

    @property
    def key(self) -> tuple[str, str, str, str]:
        return (self.league, self.home, self.away, self.prediction)


def journal_league(competition: str) -> str:
    return JOURNAL_LEAGUE_NAMES.get(competition, competition)


def competition_code(competition: str) -> str | None:
    return COMPETITION_CODES.get(competition)


def journal_team(name: str) -> str:
    known = JOURNAL_TEAM_NAMES.get(name)
    if known is not None:
        return known
    for suffix in _TEAM_SUFFIXES:
        if name.endswith(suffix):
            return name[: -len(suffix)].strip()
    return name.strip()


def journal_prediction(market: str, selection_en: str) -> str:
    try:
        return JOURNAL_PREDICTIONS[(market, selection_en)]
    except KeyError:
        raise ValueError(f"unsupported journal prediction {market}/{selection_en}") from None


def is_correct(market: str, selection_en: str, home_goals: int, away_goals: int) -> bool:
    if market == "1X2":
        actual = (
            "HOME"
            if home_goals > away_goals
            else "AWAY"
            if home_goals < away_goals
            else "DRAW"
        )
        return selection_en == actual
    if market == "TOTAL_2_5":
        actual = "OVER 2.5" if home_goals + away_goals >= 3 else "UNDER 2.5"
        return selection_en == actual
    raise ValueError(f"unsupported journal market {market}")


def build_journal_row(
    record: Mapping[str, Any],
    *,
    home_goals: int,
    away_goals: int,
) -> JournalRow:
    market = str(record["market"])
    selection_en = str(record["selection_en"])
    league, home, away, prediction = journal_key(record)
    return JournalRow(
        league=league,
        home=home,
        away=away,
        prediction=prediction,
        grade=str(record["grade"]),
        result="Correct"
        if is_correct(market, selection_en, home_goals, away_goals)
        else "Incorrect",
        kickoff_date=journal_date(str(record["kickoff_utc"])),
    )


def journal_key(record: Mapping[str, Any]) -> tuple[str, str, str, str]:
    """Identity of a journal row, computable before the match result exists."""

    return (
        journal_league(str(record["competition"])),
        journal_team(str(record["home_team"])),
        journal_team(str(record["away_team"])),
        journal_prediction(str(record["market"]), str(record["selection_en"])),
    )


def journal_date(kickoff_utc: str) -> str:
    """Calendar date in WIB, matching how alerts present kickoff times."""

    return datetime.fromisoformat(kickoff_utc).astimezone(_WIB).date().isoformat()


def notion_properties(row: JournalRow) -> dict[str, object]:
    """Build the tracker's property payload, matching its existing schema."""

    return {
        "Date": {"date": {"start": row.kickoff_date}},
        "League": {"select": {"name": row.league}},
        "Home": {"rich_text": [{"text": {"content": row.home}}]},
        "Away": {"rich_text": [{"text": {"content": row.away}}]},
        "Prediction": {"select": {"name": row.prediction}},
        "Grade": {"select": {"name": row.grade}},
        "Result": {"select": {"name": row.result}},
    }


def existing_row_keys(rows: list[Mapping[str, Any]]) -> set[tuple[str, str, str, str]]:
    """Extract idempotency keys from already-stored Notion rows."""

    keys: set[tuple[str, str, str, str]] = set()
    for row in rows:
        properties = row.get("properties") or {}
        league = _select_name(properties, "League")
        home = _rich_text(properties, "Home")
        away = _rich_text(properties, "Away")
        prediction = _select_name(properties, "Prediction")
        if league and home and away and prediction:
            keys.add((league, home, away, prediction))
    return keys


def _select_name(properties: Mapping[str, Any], name: str) -> str:
    prop = properties.get(name) or {}
    return str((prop.get("select") or {}).get("name") or "")


def _rich_text(properties: Mapping[str, Any], name: str) -> str:
    prop = properties.get(name) or {}
    parts = prop.get("rich_text") or []
    return "".join(str(part.get("plain_text", "")) for part in parts).strip()
