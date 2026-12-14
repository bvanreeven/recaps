from __future__ import annotations

from datetime import timedelta

from . import fixtures
from .common import DATA_DIR, format_time, load_json, load_yaml, now_utc, parse_time, save_json
from .logos import ensure_assets
from .matchers import MATCHERS
from .youtube import ChannelCache, fetch_metadata

BACKFILL_ITEMS = 3000
INCREMENTAL_ITEMS = 600
MISSING_AFTER = timedelta(hours=30)


def season_path(sport_id: str, competition_id: str, season_id: str):
    return DATA_DIR / sport_id / competition_id / f"{season_id}.json"


def iter_seasons(config: dict, only: str | None = None):
    for sport in config["sports"]:
        for competition in sport["competitions"]:
            if only and only not in (sport["id"], competition["id"]):
                continue
            for season_id in competition["seasons"]:
                yield sport, competition, str(season_id)


def enrich_teams(events: list, teams: dict) -> None:
    for event in events:
        for side in ("home", "away"):
            team = event.get(side)
            if not team:
                continue
            extra = teams.get(team["provider_name"], {})
            team["display"] = extra.get("display", team["provider_name"])
            team["names"] = sorted(set(team["names"]) | {team["display"]} | set(extra.get("aliases", [])))


def load_events(sport, competition, season_id, teams, skip_fixtures: bool, log) -> list:
    path = season_path(sport["id"], competition["id"], season_id)
    existing = load_json(path, {}).get("events", [])
    if skip_fixtures and existing:
        events = existing
    else:
        try:
            events = fixtures.fetch_events(competition["fixtures"], season_id, competition)
        except Exception as e:
            log(f"  ! fixtures {competition['id']} {season_id}: {e} (keeping {len(existing)} stored events)")
            events = existing
    for event in events:
        for session in event["sessions"]:
            session["videos"] = []
    enrich_teams(events, teams)
    return events


def rank_videos(videos: list) -> list:
    return sorted(videos, key=lambda v: (not v["neutral"], v["priority"], v["published"]))


def run(only: str | None = None, skip_fixtures: bool = False, skip_youtube: bool = False, full_rescan: bool = False, log=print) -> None:
    config = load_yaml("competitions.yaml")
    teams = load_yaml("teams.yaml").get("teams", {})
    overrides = load_yaml("overrides.yaml")
    pins = overrides.get("pin") or {}
    ignored = set(overrides.get("ignore") or [])
    channels_config = config["channels"]

    seasons = list(iter_seasons(config, only))
    log("Fixtures")
    season_events = {}
    for sport, competition, season_id in seasons:
        events = load_events(sport, competition, season_id, teams, skip_fixtures, log)
        season_events[(sport["id"], competition["id"], season_id)] = events
        log(f"  {sport['id']}/{competition['id']}/{season_id}: {len(events)} events")
    countries = {c["country"] for s in config["sports"] for c in s["competitions"] if c.get("country")}
    ensure_assets([event for events in season_events.values() for event in events], log, countries)

    caches = {}
    for _, competition, _ in seasons:
        for source in competition["sources"]:
            key = source["channel"]
            if key not in caches:
                caches[key] = ChannelCache(key, channels_config[key]["youtube_id"])

    if not skip_youtube:
        log("YouTube")
        for key, cache in caches.items():
            depth = BACKFILL_ITEMS if (full_rescan or not cache.videos) else INCREMENTAL_ITEMS
            try:
                added = cache.refresh_listing(depth, full=full_rescan)
                log(f"  {channels_config[key]['name']}: {added} new uploads")
            except Exception as e:
                log(f"  ! {channels_config[key]['name']}: listing failed: {e}")
            cache.save()

    log("Matching")
    report = []
    matched_ids = set()
    unmatched = {}
    now = now_utc()
    for sport, competition, season_id in seasons:
        events = season_events[(sport["id"], competition["id"], season_id)]
        by_id = {e["id"]: e for e in events}
        matcher = MATCHERS[sport["matcher"]](competition, season_id, events)
        season_window = None
        if events:
            season_window = (parse_time(events[0]["start"]) - timedelta(days=30), parse_time(events[-1]["start"]) + timedelta(days=30))
        for priority, source in enumerate(competition["sources"]):
            cache = caches[source["channel"]]
            for video_id in list(cache.videos):
                if video_id in ignored or video_id in pins:
                    continue
                title = cache.videos[video_id]["title"]
                if not matcher.is_candidate(title, source):
                    if season_window and source.get("require_keywords", True) and matcher.passes_title_filter(title, source):
                        unmatched[video_id] = (source["channel"], title)
                    continue
                video = cache.ensure_metadata(video_id)
                if "published" not in video or not video.get("playable", True):
                    continue
                matches = matcher.match(title, video["published"])
                if not matches:
                    published_at = parse_time(video["published"])
                    if season_window and season_window[0] <= published_at <= season_window[1] and published_at > now - timedelta(days=60):
                        unmatched[video_id] = (source["channel"], title)
                    continue
                matched_ids.add(video_id)
                for event_id, session_id in matches:
                    attach(by_id[event_id], session_id, video_id, video, source["channel"], priority, channels_config)
            cache.save()

        prefix = f"{sport['id']}/{competition['id']}/{season_id}/"
        for video_id, target in pins.items():
            if not str(target).startswith(prefix):
                continue
            parts = str(target)[len(prefix):].split("/")
            event = by_id.get(parts[0])
            if not event:
                report.append(f"! pin {video_id}: unknown event {target}")
                continue
            channel_key, video = find_cached(caches, video_id)
            attach(event, parts[1] if len(parts) > 1 else event["sessions"][0]["id"], video_id, video, channel_key, -1, channels_config)

        matched = missing = 0
        missing_lines = []
        for event in events:
            for session in event["sessions"]:
                session["videos"] = [
                    {k: v[k] for k in ("id", "channel")}
                    for v in rank_videos(session["videos"])
                ]
                if session["videos"]:
                    matched += 1
                elif event.get("status") not in ("postponed", "cancelled", "abandoned") and parse_time(session["start"]) < now - MISSING_AFTER:
                    missing += 1
                    missing_lines.append(f"    - {describe(event, session)}  [{event['id']}]")

        save_json(season_path(sport["id"], competition["id"], season_id), {
            "sport": sport["id"],
            "competition": competition["id"],
            "season": season_id,
            "updated": format_time(now),
            "events": events,
        })
        report.append(f"{prefix[:-1]}: {matched} with video, {missing} played without video")
        report.extend(missing_lines[-15:])
        if len(missing_lines) > 15:
            report.append(f"    ... and {len(missing_lines) - 15} older")

    leftovers = [(video_id, channel, title) for video_id, (channel, title) in unmatched.items() if video_id not in matched_ids]
    report.append(f"Recap-like uploads that matched no event: {len(leftovers)}")
    for video_id, channel, title in leftovers[:40]:
        report.append(f"    ? {channels_config[channel]['name']} {video_id}: {title}")

    for cache in caches.values():
        cache.save()
    log("Report")
    for line in report:
        log("  " + line)
    (DATA_DIR / "report.txt").write_text("\n".join(report) + "\n", encoding="utf-8")


def attach(event, session_id, video_id, video, channel_key, priority, channels_config) -> None:
    session = next((s for s in event["sessions"] if s["id"] == session_id), None)
    if session is None or any(v["id"] == video_id for v in session["videos"]):
        return
    channel = channels_config.get(channel_key, {}) if channel_key else {}
    session["videos"].append({
        "id": video_id,
        "channel": channel.get("name", "YouTube"),
        "neutral": bool(channel.get("neutral_titles", False)),
        "priority": priority,
        "published": video.get("published", ""),
    })


def find_cached(caches, video_id):
    for key, cache in caches.items():
        if video_id in cache.videos:
            return key, cache.ensure_metadata(video_id)
    try:
        return None, fetch_metadata(video_id)
    except Exception:
        return None, {}


def describe(event, session) -> str:
    when = session["start"][:10]
    if event["kind"] == "match":
        return f"{when} {event['home']['display']} - {event['away']['display']}"
    return f"{when} {event['name']} {session['label']}"
