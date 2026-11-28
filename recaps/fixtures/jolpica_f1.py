from __future__ import annotations

from ..common import http_get_json, parse_time, format_time

URL = "https://api.jolpi.ca/ergast/f1/{season}.json?limit=100"

SESSIONS = [
    ("FirstPractice", "fp1", "Vrije training 1"),
    ("SecondPractice", "fp2", "Vrije training 2"),
    ("ThirdPractice", "fp3", "Vrije training 3"),
    ("SprintQualifying", "sprint_qualifying", "Sprintkwalificatie"),
    ("SprintShootout", "sprint_qualifying", "Sprintkwalificatie"),
    ("Sprint", "sprint", "Sprint"),
    ("Qualifying", "qualifying", "Kwalificatie"),
]

GP_NAMES_NL = {
    "Australian": "Australië", "Chinese": "China", "Japanese": "Japan", "Bahrain": "Bahrein",
    "Saudi Arabian": "Saoedi-Arabië", "Miami": "Miami", "Emilia Romagna": "Emilia-Romagna",
    "Monaco": "Monaco", "Spanish": "Spanje", "Barcelona": "Barcelona", "Barcelona-Catalunya": "Barcelona",
    "Canadian": "Canada", "Austrian": "Oostenrijk", "British": "Groot-Brittannië", "Belgian": "België",
    "Hungarian": "Hongarije", "Dutch": "Nederland", "Italian": "Italië", "Madrid": "Madrid",
    "Azerbaijan": "Azerbeidzjan", "Singapore": "Singapore", "United States": "Verenigde Staten",
    "Mexico City": "Mexico", "São Paulo": "Brazilië", "Brazilian": "Brazilië", "Las Vegas": "Las Vegas",
    "Qatar": "Qatar", "Abu Dhabi": "Abu Dhabi", "Portuguese": "Portugal", "Turkish": "Turkije",
}

HOST_NL = {"Malaysia": "Maleisië"}

COUNTRIES_NL = {
    "Australia": "Australië", "China": "China", "Japan": "Japan", "Bahrain": "Bahrein", "Saudi Arabia": "Saoedi-Arabië",
    "USA": "Verenigde Staten", "United States": "Verenigde Staten", "Italy": "Italië", "Monaco": "Monaco",
    "Spain": "Spanje", "Canada": "Canada", "Austria": "Oostenrijk", "UK": "Verenigd Koninkrijk",
    "United Kingdom": "Verenigd Koninkrijk", "Belgium": "België", "Hungary": "Hongarije", "Netherlands": "Nederland",
    "Azerbaijan": "Azerbeidzjan", "Singapore": "Singapore", "Mexico": "Mexico", "Brazil": "Brazilië",
    "Qatar": "Qatar", "UAE": "Verenigde Arabische Emiraten", "Malaysia": "Maleisië", "Portugal": "Portugal",
    "Turkey": "Turkije", "Türkiye": "Turkije",
}


COUNTRY_CODES = {
    "Australia": "au", "China": "cn", "Japan": "jp", "Bahrain": "bh", "Saudi Arabia": "sa", "USA": "us",
    "United States": "us", "Italy": "it", "Monaco": "mc", "Spain": "es", "Canada": "ca", "Austria": "at",
    "UK": "gb", "United Kingdom": "gb", "Belgium": "be", "Hungary": "hu", "Netherlands": "nl", "Azerbaijan": "az",
    "Singapore": "sg", "Mexico": "mx", "Brazil": "br", "Qatar": "qa", "UAE": "ae", "Malaysia": "my",
    "Portugal": "pt", "Turkey": "tr", "Türkiye": "tr", "France": "fr", "Germany": "de", "Russia": "ru",
    "Vietnam": "vn", "South Africa": "za", "Argentina": "ar", "India": "in", "Korea": "kr", "Thailand": "th",
}


def _dutch_name(race_name: str) -> str:
    base, _, suffix = race_name.partition(" Grand Prix")
    for english, dutch in HOST_NL.items():
        suffix = suffix.replace(english, dutch)
    return f"GP van {GP_NAMES_NL.get(base, base)}{suffix}"


def _time(block: dict) -> str | None:
    if not block or "date" not in block:
        return None
    return format_time(parse_time(block["date"] + "T" + block.get("time", "12:00:00Z")))


def fetch_events(fixture_config: dict, season_id: str) -> list:
    data = http_get_json(URL.format(season=season_id))
    events = []
    for race in data["MRData"]["RaceTable"]["Races"]:
        wanted = set(fixture_config.get("sessions") or [])
        sessions = []
        for key, session_id, label in SESSIONS:
            start = _time(race.get(key))
            if start and (not wanted or session_id in wanted):
                sessions.append({"id": session_id, "label": label, "start": start})
        race_start = _time(race)
        if not wanted or "race" in wanted:
            sessions.append({"id": "race", "label": "Race", "start": race_start})
        sessions.sort(key=lambda s: s["start"])
        location = race["Circuit"]["Location"]
        country = COUNTRIES_NL.get(location["country"], location["country"])
        events.append({
            "id": f"f1:{season_id}:{race['round']}",
            "kind": "weekend",
            "start": sessions[0]["start"] if sessions else race_start,
            "end": race_start,
            "round": int(race["round"]),
            "name": _dutch_name(race["raceName"]),
            "provider_name": race["raceName"],
            "location": location["locality"] if location["locality"] == country else f"{location['locality']}, {country}",
            "country_code": COUNTRY_CODES.get(location["country"], ""),
            "stage": "",
            "status": "scheduled",
            "sessions": sessions,
        })
    return events
