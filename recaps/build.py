from __future__ import annotations

import hashlib
import shutil
from datetime import timedelta
from zoneinfo import ZoneInfo

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup

from .common import OUTPUT_DIR, SITE_SRC, format_time, load_json, load_yaml, now_utc, parse_time
from .logos import FLAG_DIR, TEAM_DIR, flag_file, team_file
from .update import season_path

DAYS = ["maandag", "dinsdag", "woensdag", "donderdag", "vrijdag", "zaterdag", "zondag"]
MONTHS = ["januari", "februari", "maart", "april", "mei", "juni", "juli", "augustus", "september", "oktober", "november", "december"]
SHORT_MONTHS = ["jan", "feb", "mrt", "apr", "mei", "jun", "jul", "aug", "sep", "okt", "nov", "dec"]
SEASON_LEAD_DAYS = 60
ROUND_SPAN_DAYS = 4
NEXT_STARTS = 40
TILE_SIZES = ("large", "medium", "small")


def sport_dir(sport: dict, default_sport: dict) -> str:
    return "" if sport is default_sport else sport["id"] + "/"


def season_url(sport, competition, season_id) -> str:
    return f"{sport['id']}/{competition['id']}/{season_id}.html"


def season_label(season_id: str) -> str:
    if "-" in season_id:
        start, end = season_id.split("-")
        return f"{start}/{end}"
    return season_id


class Builder:
    def __init__(self):
        self.config = load_yaml("competitions.yaml")
        self.site = self.config["site"]
        self.tz = ZoneInfo(self.site.get("timezone", "Europe/Amsterdam"))
        self.sports = self.config["sports"]
        self.default_sport = self.sports[0]
        self.now = now_utc()
        self.env = Environment(
            loader=FileSystemLoader(str(SITE_SRC / "templates")),
            autoescape=select_autoescape(["html"]),
            trim_blocks=True,
            lstrip_blocks=True,
        )
        self.env.filters["local_day"] = self.local_day
        self.env.filters["local_time"] = lambda v: parse_time(v).astimezone(self.tz).strftime("%H:%M")
        self.env.filters["local_date_iso"] = lambda v: parse_time(v).astimezone(self.tz).strftime("%Y-%m-%d")
        self.env.filters["short_date"] = self.short_date
        self.env.filters["long_date"] = self.long_date
        self.env.filters["date_range"] = self.date_range
        self.env.filters["next_label"] = self.next_label
        self.env.filters["crest"] = lambda team: f"static/teams/{team_file(team['id']).name}" if team_file(team["id"]).exists() else ""
        self.env.filters["flag"] = lambda code: f"static/flags/{flag_file(code).name}" if code and flag_file(code).exists() else ""
        self.env.filters["season_label"] = season_label
        shorts = {c["name"]: c.get("short", c["name"]) for c in self.config["channels"].values()}
        self.env.filters["short_channel"] = lambda name: shorts.get(name, name)
        self.asset_version = ""

    def local_day(self, value: str) -> str:
        dt = parse_time(value).astimezone(self.tz)
        return f"{DAYS[dt.weekday()].capitalize()} {dt.day} {MONTHS[dt.month - 1]} {dt.year}"

    def short_date(self, value: str) -> str:
        dt = parse_time(value).astimezone(self.tz)
        return f"{dt.day} {SHORT_MONTHS[dt.month - 1]}"

    def long_date(self, value: str) -> Markup:
        dt = parse_time(value).astimezone(self.tz)
        return Markup(f'{dt.day} <span class="month-long">{MONTHS[dt.month - 1]}</span><span class="month-short">{SHORT_MONTHS[dt.month - 1]}</span>')

    def date_range(self, start: str, end: str) -> Markup:
        first, last = (parse_time(v).astimezone(self.tz) for v in (start, end))
        if first.date() == last.date():
            return self.long_date(end)
        if (first.year, first.month) == (last.year, last.month):
            return Markup(f"{first.day} – {self.long_date(end)}")
        return Markup(f"{self.long_date(start)} – {self.long_date(end)}")

    def next_label(self, value: str) -> str:
        dt = parse_time(value).astimezone(self.tz)
        return f"{DAYS[dt.weekday()][:2]} {dt.day} {SHORT_MONTHS[dt.month - 1]} {dt.strftime('%H:%M')}"

    def has_logo(self, competition) -> bool:
        return (SITE_SRC / "static" / "logos" / f"{competition['id']}.png").exists()

    def copy_static(self) -> None:
        target = OUTPUT_DIR / "static"
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(SITE_SRC / "static", target)
        for source, name in ((TEAM_DIR, "teams"), (FLAG_DIR, "flags")):
            if source.exists():
                shutil.copytree(source, target / name)
        digest = hashlib.sha1()
        for path in sorted(target.rglob("*")):
            if path.is_file():
                digest.update(path.read_bytes())
        self.asset_version = digest.hexdigest()[:10]
        (OUTPUT_DIR / ".nojekyll").write_text("")

    def og_image(self, *ids: str) -> str:
        return next(f"static/og/{i}.jpg" for i in ids if (SITE_SRC / "static" / "og" / f"{i}.jpg").exists())

    def render(self, template: str, path: str, **context) -> None:
        depth = path.count("/")
        context.update(
            page_url=self.site["url"] + path.removesuffix("index.html"),
            root="../" * depth,
            site=self.site,
            sports=self.sports,
            default_sport=self.default_sport,
            sport_dir=sport_dir,
            asset_version=self.asset_version,
            built=self.now.astimezone(self.tz).strftime("%d-%m-%Y %H:%M"),
        )
        out = OUTPUT_DIR / path
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(self.env.get_template(template).render(**context), encoding="utf-8")

    def load_season(self, sport, competition, season_id):
        return load_json(season_path(sport["id"], competition["id"], season_id), {"events": []})

    def stages(self, events: list) -> list:
        by_label = {}
        for event in events:
            by_label.setdefault(event.get("stage") or "", []).append(event)
        return [{"label": label, "days": self.days(stage_events)} for label, stage_events in by_label.items()]

    def main_stage(self, events: list) -> str:
        counts = {}
        for event in events:
            counts[event.get("stage") or ""] = counts.get(event.get("stage") or "", 0) + 1
        return max(counts, key=counts.get) if counts else ""

    def days(self, events: list) -> list:
        days = []
        for event in events:
            day = parse_time(event["start"]).astimezone(self.tz).strftime("%Y-%m-%d")
            if not days or days[-1]["date"] != day:
                days.append({"date": day, "label": self.local_day(event["start"]), "events": []})
            days[-1]["events"].append(event)
        return days

    def current_season(self, sport, competition):
        fallback = None
        for season_id in reversed([str(x) for x in competition["seasons"]]):
            events = sorted(self.load_season(sport, competition, season_id)["events"], key=lambda e: (e["start"], e["id"]))
            if not events:
                continue
            if parse_time(events[0]["start"]) - timedelta(days=SEASON_LEAD_DAYS) <= self.now:
                return season_id, events
            fallback = (season_id, events)
        return fallback or (str(competition["seasons"][-1]), [])

    def latest_round(self, events: list) -> list:
        with_video = [e for e in events if any(s.get("videos") for s in e["sessions"])]
        if not with_video:
            return []
        cutoff = parse_time(with_video[-1]["start"]) - timedelta(days=ROUND_SPAN_DAYS)
        return [e for e in with_video if parse_time(e["start"]) >= cutoff]

    def hub_competitions(self, sport) -> list:
        entries = []
        for competition in sport["competitions"]:
            seasons = [str(x) for x in competition["seasons"]]
            season_id, events = self.current_season(sport, competition)
            later = seasons[seasons.index(season_id) + 1:]
            latest = self.latest_round(events)
            finished = [e for e in events if parse_time(e.get("end", e["start"])) < self.now]
            entries.append({
                "competition": competition,
                "seasons": list(reversed(seasons)),
                "season_id": season_id,
                "url": season_url(sport, competition, season_id),
                "events": events,
                "main_stage": self.main_stage(events),
                "latest": latest,
                "latest_videos": [" ".join(v["id"] for s in e["sessions"] for v in s.get("videos", [])) for e in latest],
                "next_starts": self.next_starts(events),
                "logo": self.has_logo(competition),
                "finished": len(finished),
                "pending_seasons": [x for x in later if not self.load_season(sport, competition, x)["events"]],
            })
        return entries

    def next_starts(self, events: list) -> list:
        cutoff = self.now - timedelta(hours=2)
        starts = [e["start"] for e in events if parse_time(e["start"]) > cutoff and e.get("status") not in ("postponed", "cancelled")]
        return starts[:NEXT_STARTS]

    def home_tiles(self, sport, entries: list) -> list:
        by_id = {entry["competition"]["id"]: entry for entry in entries}
        tiles = []
        for item in sport.get("home", []):
            competition_id, size = next(iter(item.items())) if isinstance(item, dict) else (item, "medium")
            if competition_id not in by_id:
                raise ValueError(f"home: unknown competition {competition_id!r} in sport {sport['id']!r}")
            if size not in TILE_SIZES:
                raise ValueError(f"home: size of {competition_id!r} must be one of {', '.join(TILE_SIZES)}")
            tiles.append({**by_id.pop(competition_id), "size": size})
        tiles.extend({**entry, "size": "small"} for entry in by_id.values())
        return tiles

    def run(self) -> None:
        OUTPUT_DIR.mkdir(exist_ok=True)
        self.copy_static()
        for sport in self.sports:
            hub_path = sport_dir(sport, self.default_sport) + "index.html"
            for competition in sport["competitions"]:
                seasons = [str(s) for s in competition["seasons"]]
                for season_id in seasons:
                    data = self.load_season(sport, competition, season_id)
                    events = sorted(data["events"], key=lambda e: (e["start"], e["id"]))
                    self.render(
                        "season.html",
                        season_url(sport, competition, season_id),
                        page_title=f"{competition['name']} {season_label(season_id)}",
                        description=f"Alle samenvattingen van de {competition['name']} {season_label(season_id)}, zonder spoilers.",
                        og_image=self.og_image(competition["id"], sport["id"]),
                        current_sport=sport,
                        competition=competition,
                        has_logo=self.has_logo(competition),
                        season_id=season_id,
                        seasons=seasons,
                        stages=self.stages(events),
                        updated=data.get("updated"),
                    )
            entries = self.hub_competitions(sport)
            self.render(
                "hub_f1.html" if sport["matcher"] == "f1" else "hub_football.html",
                hub_path,
                page_title=sport["name"],
                description=sport["description"],
                og_image=self.og_image(sport["id"]),
                current_sport=sport,
                entries=entries,
                tiles=self.home_tiles(sport, entries),
                season_url=season_url,
            )
        print(f"Built site into {OUTPUT_DIR} at {format_time(self.now)}")


def run() -> None:
    Builder().run()
