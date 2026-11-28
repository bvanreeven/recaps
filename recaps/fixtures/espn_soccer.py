from __future__ import annotations

import re
from datetime import date

from ..common import http_get_json, parse_time, format_time

BASE = "https://site.api.espn.com/apis/site/v2/sports/soccer/{league}/scoreboard?dates={month}&limit=500"

STAGE_LABELS = {
    "regular-season": "",
    "league-phase": "Competitiefase",
    "first-preliminary-round": "1e voorronde",
    "second-preliminary-round": "2e voorronde",
    "first-round": "1e voorronde",
    "second-round": "2e voorronde",
    "third-round": "3e voorronde",
    "playoff-round": "Play-offronde",
    "knockout-round-playoffs": "Tussenronde",
    "round-of-32": "Zestiende finales",
    "round-of-16": "Achtste finales",
    "quarterfinals": "Kwartfinales",
    "semifinals": "Halve finales",
    "3rd-place-match": "Troostfinale",
    "final": "Finale",
    "relegation-playoffs": "Degradatieduels",
    "playoffs": "Play-offs",
}

STATUS = {"pre": "scheduled", "in": "live", "post": "finished"}
CANCELLED = {"STATUS_POSTPONED": "postponed", "STATUS_CANCELED": "cancelled", "STATUS_ABANDONED": "abandoned"}


def _months(season_id: str):
    start_year = int(season_id.split("-")[0])
    month = date(start_year, 7, 1)
    end = date(start_year + 1, 7, 1)
    while month < end:
        yield month.strftime("%Y%m")
        month = date(month.year + (month.month == 12), month.month % 12 + 1, 1)


def _stage(slug: str, labels: dict) -> str:
    if slug in labels:
        return labels[slug]
    if re.match(r"^\d{4}-\d{2}-", slug):
        return ""
    return slug.replace("-", " ").capitalize()


def _team(competitor: dict) -> dict:
    team = competitor["team"]
    names = [team.get("displayName"), team.get("shortDisplayName"), team.get("name"), team.get("location")]
    return {
        "id": "espn:" + str(team["id"]),
        "provider_name": team.get("displayName", ""),
        "names": sorted({n for n in names if n}),
        "abbreviation": team.get("abbreviation", ""),
        "logo": team.get("logo", ""),
    }


def fetch_events(fixture_config: dict, season_id: str) -> list:
    leagues = fixture_config.get("leagues") or [fixture_config["league"]]
    season_year = int(season_id.split("-")[0])
    labels = {**STAGE_LABELS, **(fixture_config.get("stage_labels") or {})}
    events = {}
    for league, month in ((league, month) for league in leagues for month in _months(season_id)):
        data = http_get_json(BASE.format(league=league, month=month))
        for e in data.get("events", []):
            season = e.get("season", {})
            if season.get("year") != season_year:
                continue
            competition = e["competitions"][0]
            competitors = competition["competitors"]
            home = next((c for c in competitors if c.get("homeAway") == "home"), competitors[0])
            away = next((c for c in competitors if c.get("homeAway") == "away"), competitors[1])
            status_type = e["status"]["type"]
            status = CANCELLED.get(status_type.get("name"), STATUS.get(status_type.get("state"), "scheduled"))
            leg = (competition.get("leg") or {}).get("displayValue")
            group = (competition.get("group") or {}).get("name") if isinstance(competition.get("group"), dict) else None
            events["espn:" + str(e["id"])] = {
                "id": "espn:" + str(e["id"]),
                "kind": "match",
                "start": format_time(parse_time(e["date"])),
                "stage": _stage(season.get("slug", ""), labels),
                "leg": leg,
                "group": group,
                "status": status,
                "home": _team(home),
                "away": _team(away),
                "sessions": [{"id": "match", "label": "Samenvatting", "start": format_time(parse_time(e["date"]))}],
            }
    return sorted(events.values(), key=lambda ev: (ev["start"], ev["id"]))
