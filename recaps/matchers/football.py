from __future__ import annotations

import re
from datetime import timedelta

from ..common import contains_phrase, normalize, parse_time

SEPARATOR = re.compile(r"\s+(?:-|–|—|vs\.?|v\.?)\s+", re.IGNORECASE)
RECAP_WORDS = ("samenvatting", "highlights")
DROPPED_TOKENS = {"fc", "sc", "afc", "cf", "fk", "sv", "bv", "cp", "ac", "as", "ssc", "club", "the", "1"}
GENERIC_TOKENS = {"city", "united", "real", "sporting", "athletic", "atletico", "inter", "olympique", "borussia", "town", "county"}
QUALIFIER_TOKENS = {"jong", "vrouwen", "women", "dames", "u17", "u19", "u21", "u23", "o17", "o19", "o21", "o23", "onder"}
WOMEN_MARKER = re.compile(r"\((?:v|w|vrouwen|women)\)", re.IGNORECASE)
WINDOW_BEFORE = timedelta(hours=3)
WINDOW_AFTER = timedelta(days=10)


def season_tags(season_id: str) -> list:
    if "-" not in season_id:
        return [season_id]
    start, end = season_id.split("-")
    start_full = int(start)
    end_full = start_full + 1
    return [f"{start[2:]}/{end}", f"{start_full}/{end}", f"{start_full}/{end_full}", f"{start_full}-{end}", f"{start_full}-{end_full}"]


def _tokens(name: str) -> list:
    tokens = [t for t in re.split(r"[^a-z0-9]+", normalize(name.replace(".", ""))) if t]
    return [t for t in tokens if t not in DROPPED_TOKENS] or tokens


def _token_equal(a: str, b: str) -> bool:
    return a == b or (min(len(a), len(b)) >= 3 and (a.startswith(b) or b.startswith(a)))


def name_score(title_name: str, team_names: list) -> int:
    title_tokens = _tokens(title_name)
    if not title_tokens:
        return 0
    best = 0
    for team_name in team_names:
        team_tokens = _tokens(team_name)
        if not team_tokens:
            continue
        if (set(title_tokens) ^ set(team_tokens)) & QUALIFIER_TOKENS:
            continue
        if title_tokens == team_tokens:
            return 3
        title_in_team = all(any(_token_equal(a, b) for b in team_tokens) for a in title_tokens)
        team_in_title = all(any(_token_equal(a, b) for a in title_tokens) for b in team_tokens)
        if title_in_team or team_in_title:
            best = max(best, 2)
        elif any(len(a) >= 4 and a not in GENERIC_TOKENS and _token_equal(a, b) for a in title_tokens for b in team_tokens):
            best = max(best, 1)
    return best


def title_pairs(title: str) -> list:
    pairs = []
    for segment in title.split("|"):
        if WOMEN_MARKER.search(segment):
            continue
        segment = re.sub(r"\([^)]*\)", " ", segment)
        segment = re.sub(r"^\W+|\W+$", "", segment.strip())
        segment = re.sub(r"^(?:samenvatting|highlights)\b[:\s]*", "", segment, flags=re.IGNORECASE)
        parts = SEPARATOR.split(segment)
        if len(parts) != 2:
            continue
        home, away = (re.sub(r"^\W+|[^\w.]+$", "", p.strip()) for p in parts)
        if home and away and len(home) <= 40 and len(away) <= 40:
            pairs.append((home, away))
    return pairs


class FootballMatcher:
    def __init__(self, competition: dict, season_id: str, events: list):
        self.keywords = competition.get("keywords", [])
        self.tags = season_tags(season_id)
        self.events = [e for e in events if e.get("status") not in ("cancelled",)]
        self.team_names = [e[side]["names"] for e in self.events for side in ("home", "away")]

    def passes_title_filter(self, title: str, source: dict) -> bool:
        normalized = normalize(title)
        if source.get("require_keywords", True):
            lowered = title.lower()
            if not any(contains_phrase(normalized, k) for k in self.keywords):
                return False
            if not any(tag in lowered for tag in self.tags):
                return False
        elif not any(w in normalized for w in RECAP_WORDS):
            return False
        return bool(title_pairs(title))

    def is_candidate(self, title: str, source: dict) -> bool:
        if not self.passes_title_filter(title, source):
            return False
        minimum = 1 if source.get("require_keywords", True) else 2
        for home, away in title_pairs(title):
            if max((name_score(home, n) for n in self.team_names), default=0) >= minimum and \
                    max((name_score(away, n) for n in self.team_names), default=0) >= minimum:
                return True
        return False

    def match(self, title: str, published: str) -> list:
        published_at = parse_time(published)
        candidates = []
        for home, away in title_pairs(title):
            for event in self.events:
                kickoff = parse_time(event["start"])
                if not (kickoff - WINDOW_BEFORE <= published_at <= kickoff + WINDOW_AFTER):
                    continue
                home_score = name_score(home, event["home"]["names"])
                away_score = name_score(away, event["away"]["names"])
                if home_score and away_score:
                    candidates.append((home_score + away_score, kickoff, event["id"]))
        if not candidates:
            return []
        candidates.sort(reverse=True)
        best = candidates[0]
        return [(best[2], "match")]
