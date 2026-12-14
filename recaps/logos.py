from __future__ import annotations

import urllib.parse

from .common import DATA_DIR, http_get_bytes

LOGO_DIR = DATA_DIR / "logos"
TEAM_DIR = LOGO_DIR / "teams"
TEAM_LARGE_DIR = LOGO_DIR / "teams-large"
FLAG_DIR = LOGO_DIR / "flags"
TEAM_URL = "https://a.espncdn.com/combiner/i?img={path}&w=64&h=64&transparent=true"
TEAM_LARGE_URL = "https://a.espncdn.com/combiner/i?img={path}&w=256&h=256&transparent=true"
FLAG_URL = "https://flagcdn.com/{code}.svg"


def team_file(team_id: str):
    return TEAM_DIR / f"{team_id.replace(':', '-')}.png"


def team_large_file(team_id: str):
    return TEAM_LARGE_DIR / f"{team_id.replace(':', '-')}.png"


def download_large(url: str) -> bytes:
    path = urllib.parse.urlparse(url).path
    try:
        return http_get_bytes(TEAM_LARGE_URL.format(path=path.replace("/500/", "/500-dark/")), retries=2)
    except RuntimeError:
        return http_get_bytes(TEAM_LARGE_URL.format(path=path), retries=2)


def flag_file(code: str):
    return FLAG_DIR / f"{code}.svg"


def ensure_assets(events: list, log, flag_codes=()) -> None:
    TEAM_DIR.mkdir(parents=True, exist_ok=True)
    TEAM_LARGE_DIR.mkdir(parents=True, exist_ok=True)
    FLAG_DIR.mkdir(parents=True, exist_ok=True)
    teams = {}
    codes = set(flag_codes)
    for event in events:
        for side in ("home", "away"):
            team = event.get(side)
            if team and team.get("logo"):
                teams[team["id"]] = team["logo"]
        if event.get("country_code"):
            codes.add(event["country_code"])
    added = failed = 0
    for team_id, url in teams.items():
        target = team_file(team_id)
        if not target.exists():
            try:
                target.write_bytes(http_get_bytes(TEAM_URL.format(path=urllib.parse.urlparse(url).path), retries=2))
                added += 1
            except RuntimeError:
                failed += 1
        large = team_large_file(team_id)
        if not large.exists():
            try:
                large.write_bytes(download_large(url))
                added += 1
            except RuntimeError:
                failed += 1
    for code in codes:
        target = flag_file(code)
        if target.exists():
            continue
        try:
            target.write_bytes(http_get_bytes(FLAG_URL.format(code=code), retries=2))
            added += 1
        except RuntimeError:
            failed += 1
    if added or failed:
        log(f"  logos and flags: {added} downloaded" + (f", {failed} failed" if failed else ""))
