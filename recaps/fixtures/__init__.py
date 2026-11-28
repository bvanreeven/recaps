from . import espn_soccer, jolpica_f1

PROVIDERS = {
    "espn_soccer": espn_soccer.fetch_events,
    "jolpica_f1": jolpica_f1.fetch_events,
}


def fetch_events(fixture_config: dict, season_id: str, competition: dict) -> list:
    config = dict(fixture_config)
    if "sessions" in competition:
        config["sessions"] = competition["sessions"]
    return PROVIDERS[fixture_config["provider"]](config, season_id)
