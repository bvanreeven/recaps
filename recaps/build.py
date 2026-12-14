from __future__ import annotations

import hashlib
import re
import shutil
from datetime import timedelta
from zoneinfo import ZoneInfo

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup

from .common import OUTPUT_DIR, SITE_SRC, format_time, load_json, load_yaml, now_utc, parse_time, save_json, strip_accents
from .logos import FLAG_DIR, TEAM_DIR, flag_file, team_file
from .og import OG_DIR, card_path, club_card_key, ensure_cards, initials
from .update import season_path

DAYS = ["maandag", "dinsdag", "woensdag", "donderdag", "vrijdag", "zaterdag", "zondag"]
MONTHS = ["januari", "februari", "maart", "april", "mei", "juni", "juli", "augustus", "september", "oktober", "november", "december"]
SHORT_MONTHS = ["jan", "feb", "mrt", "apr", "mei", "jun", "jul", "aug", "sep", "okt", "nov", "dec"]
SEASON_LEAD_DAYS = 60
ROUND_SPAN_DAYS = 4
NEXT_STARTS = 40
TILE_SIZES = ("large", "medium", "small")
WATCHLIST_PAST_DAYS = 21
WATCHLIST_AHEAD_DAYS = 8
WATCHLIST_SECTIONS = [("nieuw", "Nieuw"), ("onderweg", "Onderweg"), ("binnenkort", "Binnenkort"), ("eerder", "Eerder"), ("gezien", "Gezien")]


def sport_dir(sport: dict) -> str:
    return sport["id"] + "/"


def season_url(sport, competition, season_id) -> str:
    return f"{sport['id']}/{competition['id']}/{season_id}.html"


def club_slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", strip_accents(name).lower()).strip("-")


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
        self.club_urls = {}
        self.env.filters["club_url"] = lambda team: self.club_urls.get(team.get("id"), "")
        self.env.filters["initials"] = initials
        self.env.filters["video_ids"] = lambda sessions: " ".join(v["id"] for s in sessions for v in s.get("videos", []))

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
        for source, name in ((TEAM_DIR, "teams"), (FLAG_DIR, "flags"), (OG_DIR, "og")):
            if source.exists():
                shutil.copytree(source, target / name, dirs_exist_ok=True)
        digest = hashlib.sha1()
        for path in sorted(target.rglob("*")):
            if path.is_file():
                digest.update(path.read_bytes())
        self.asset_version = digest.hexdigest()[:10]
        (OUTPUT_DIR / ".nojekyll").write_text("")

    def og_image(self, *keys: str) -> str:
        return next(f"static/og/{key}.jpg" for key in keys if card_path(key).exists())

    def render(self, template: str, path: str, **context) -> None:
        depth = path.count("/")
        context.update(
            page_url=self.site["url"] + path.removesuffix("index.html"),
            root="../" * depth,
            site=self.site,
            sports=self.sports,
            sport_dir=sport_dir,
            asset_version=self.asset_version,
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
        sizes = sport.get("home", {})
        unknown = set(sizes) - {entry["competition"]["id"] for entry in entries}
        if unknown:
            raise ValueError(f"home: unknown competition {sorted(unknown)[0]!r} in sport {sport['id']!r}")
        tiles = []
        for entry in entries:
            size = sizes.get(entry["competition"]["id"], "small")
            if size not in TILE_SIZES:
                raise ValueError(f"home: size of {entry['competition']['id']!r} must be one of {', '.join(TILE_SIZES)}")
            tiles.append({**entry, "size": size})
        return tiles

    def round_anchor(self, value: str):
        day = parse_time(value).astimezone(self.tz).date()
        return day - timedelta(days=(3, 0, 1, 2, 0, 1, 2)[day.weekday()])

    def watchlist(self) -> list:
        low = self.now - timedelta(days=WATCHLIST_PAST_DAYS)
        high = self.now + timedelta(days=WATCHLIST_AHEAD_DAYS)
        cards = []
        for sport in self.sports:
            for competition in sport["competitions"]:
                season_id, events = self.current_season(sport, competition)
                url = season_url(sport, competition, season_id)
                window = [e for e in events if low <= parse_time(e["start"]) <= high]
                base = {"sport": sport, "competition": competition, "logo": self.has_logo(competition)}
                rounds = {}
                for event in window:
                    if event["kind"] == "weekend":
                        cards.append({**base, "kind": "weekend", "url": f"{url}#ronde-{event['round']}", "event": event,
                                      "start": event["sessions"][0]["start"], "end": event["sessions"][-1]["start"]})
                    else:
                        rounds.setdefault(self.round_anchor(event["start"]), []).append(event)
                for round_events in rounds.values():
                    stages = list(dict.fromkeys(e.get("stage") or "" for e in round_events))
                    cards.append({**base, "kind": "matches", "url": url, "events": round_events,
                                  "stage": stages[0] if len(stages) == 1 else "",
                                  "start": round_events[0]["start"], "end": round_events[-1]["start"]})
        return sorted(cards, key=lambda card: card["end"], reverse=True)

    def collect_clubs(self, sport) -> list:
        clubs = {}
        for competition in sport["competitions"]:
            for season_id in [str(s) for s in competition["seasons"]]:
                url = season_url(sport, competition, season_id)
                for event in self.load_season(sport, competition, season_id)["events"]:
                    for side in ("home", "away"):
                        team = event.get(side)
                        if not team:
                            continue
                        club = clubs.setdefault(team["id"], {"team": team, "competitions": {}, "matches": []})
                        club["competitions"][competition["id"]] = {"competition": competition, "url": url}
                        club["matches"].append({"event": event, "competition": competition, "url": url})
        taken = set()
        for club in sorted(clubs.values(), key=lambda c: c["team"]["display"]):
            slug = club_slug(club["team"]["display"])
            if slug in taken:
                slug += "-" + club["team"]["id"].split(":")[-1]
            taken.add(slug)
            club["url"] = f"{sport['id']}/clubs/{slug}.html"
            club["competitions"] = list(club["competitions"].values())
            counts = [sum(m["competition"] is item["competition"] for m in club["matches"]) for item in club["competitions"]]
            club["primary"] = club["competitions"][counts.index(max(counts))]["competition"]
            club["matches"].sort(key=lambda m: (m["event"]["start"], m["event"]["id"]))
            self.club_urls[club["team"]["id"]] = club["url"]
        return sorted(clubs.values(), key=lambda c: strip_accents(c["team"]["display"]).lower())

    def months(self, matches: list) -> list:
        months = []
        for match in matches:
            dt = parse_time(match["event"]["start"]).astimezone(self.tz)
            if not months or months[-1]["key"] != (dt.year, dt.month):
                months.append({"key": (dt.year, dt.month), "date": dt.strftime("%Y-%m-%d"), "label": f"{MONTHS[dt.month - 1].capitalize()} {dt.year}", "matches": []})
            months[-1]["matches"].append(match)
        return months

    def nav(self, sport, entries: list, has_clubs: bool) -> list:
        if len(sport["competitions"]) < 2:
            return []
        items = []
        for entry in entries:
            competition = entry["competition"]
            items.append({"key": competition["id"], "label": competition.get("short", competition["name"]), "url": entry["url"], "logo": entry["logo"]})
        if has_clubs:
            items.append({"key": "clubs", "label": "Clubs", "url": f"{sport['id']}/clubs/index.html"})
        return items

    def render_clubs(self, sport, clubs: list, nav: list) -> None:
        sections = []
        for competition in sport["competitions"]:
            members = [c for c in clubs if c["primary"] is competition]
            if members:
                sections.append({"competition": competition, "has_logo": self.has_logo(competition), "clubs": members})
        self.render(
            "clubs.html",
            f"{sport['id']}/clubs/index.html",
            page_title="Clubs",
            description=f"Alle {len(clubs)} clubs en landen, met hun wedstrijden en samenvattingen zonder spoilers.",
            og_image=self.og_image(sport["id"]),
            current_sport=sport,
            nav=nav,
            nav_current="clubs",
            sections=sections,
            club_count=len(clubs),
        )
        cutoff = self.now - timedelta(hours=3)
        for club in clubs:
            matches = club["matches"]
            recaps = [m for m in matches if m["event"]["sessions"][0].get("videos")]
            upcoming = [
                m for m in matches
                if parse_time(m["event"]["start"]) > cutoff and m["event"].get("status") not in ("postponed", "cancelled", "abandoned")
            ]
            self.render(
                "club.html",
                club["url"],
                page_title=club["team"]["display"],
                description=f"Alle wedstrijden en samenvattingen van {club['team']['display']}, zonder spoilers.",
                og_image=self.og_image(club_card_key(club["team"]), sport["id"]),
                current_sport=sport,
                nav=nav,
                nav_current="clubs",
                club=club,
                months=self.months(matches),
                upcoming=upcoming[:3],
                last_recap=recaps[-1] if recaps else None,
                recap_count=len(recaps),
            )

    def run(self) -> None:
        OUTPUT_DIR.mkdir(exist_ok=True)
        clubs_by_sport = {sport["id"]: self.collect_clubs(sport) if sport["matcher"] == "football" else [] for sport in self.sports}
        ensure_cards(self.sports, clubs_by_sport, print)
        self.copy_static()
        self.render(
            "home.html",
            "index.html",
            page_title="Kijklijst",
            description="De nieuwste samenvattingen van alle competities, zonder spoilers.",
            og_image=self.og_image(self.default_sport["id"]),
            current_tab="home",
            cards=self.watchlist(),
            competition_ids=[c["id"] for sport in self.sports for c in sport["competitions"]],
            sections=WATCHLIST_SECTIONS,
        )
        for sport in self.sports:
            hub_path = sport_dir(sport) + "index.html"
            clubs = clubs_by_sport[sport["id"]]
            entries = self.hub_competitions(sport)
            nav = self.nav(sport, entries, bool(clubs))
            for competition in sport["competitions"]:
                seasons = [str(s) for s in competition["seasons"]]
                for season_id in seasons:
                    data = self.load_season(sport, competition, season_id)
                    events = sorted(data["events"], key=lambda e: (e["start"], e["id"]))
                    self.render(
                        "season.html",
                        season_url(sport, competition, season_id),
                        page_title=f"{competition['name']} {season_label(season_id)}",
                        nav=nav,
                        nav_current=competition["id"],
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
            self.render(
                "hub_f1.html" if sport["matcher"] == "f1" else "hub_football.html",
                hub_path,
                page_title=sport["name"],
                nav=nav,
                description=sport["description"],
                og_image=self.og_image(sport["id"]),
                current_sport=sport,
                entries=entries,
                tiles=self.home_tiles(sport, entries),
                season_url=season_url,
            )
            if clubs:
                self.render_clubs(sport, clubs, nav)
        save_json(OUTPUT_DIR / "updated.json", {"updated": format_time(self.now)})
        print(f"Built site into {OUTPUT_DIR} at {format_time(self.now)}")


def run() -> None:
    Builder().run()
