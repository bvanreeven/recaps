from __future__ import annotations

import re
from datetime import timedelta

from ..common import contains_phrase, normalize, parse_time

SESSION_PATTERNS = [
    (re.compile(r"^(?:extended |race )highlights$"), "race"),
    (re.compile(r"^sprint (?:qualifying|shootout) highlights$"), "sprint_qualifying"),
    (re.compile(r"^sprint highlights$"), "sprint"),
    (re.compile(r"^qualifying highlights$"), "qualifying"),
    (re.compile(r"^fp([123]) highlights$"), "fp{0}"),
    (re.compile(r"^sprint ?(?:kwalificatie|shootout|qualifying) (?:gp|grand prix)\b"), "sprint_qualifying"),
    (re.compile(r"^sprint ?(?:race)? (?:gp |grand prix )?van\b"), "sprint"),
    (re.compile(r"^sprint(?: race)? (?:gp|grand prix)\b"), "sprint"),
    (re.compile(r"^(?:race )?(?:gp|grand prix) van\b"), "race"),
    (re.compile(r"^race (?:gp|grand prix)\b"), "race"),
    (re.compile(r"^kwalificatie (?:gp|grand prix)\b"), "qualifying"),
    (re.compile(r"^vrije training ([123]) (?:gp|grand prix)\b"), "fp{0}"),
]
EXCLUDED = ["f1 academy", "formule 2", "formule 3", "formula 2", "formula 3", "f2", "f3", "motogp", "moto2", "moto3"]
WINDOW_BEFORE = timedelta(hours=1)
WINDOW_AFTER = timedelta(days=5)


def title_sessions(title: str) -> list:
    found = []
    for segment in title.split("|"):
        normalized = normalize(segment)
        for pattern, session in SESSION_PATTERNS:
            m = pattern.search(normalized)
            if m:
                found.append(session.format(*m.groups()))
                break
    return found


class F1Matcher:
    def __init__(self, competition: dict, season_id: str, events: list):
        self.keywords = competition.get("keywords", [])
        self.season_id = season_id
        self.events = events
        self.session_ids = set(competition.get("sessions") or ["fp1", "fp2", "fp3", "sprint_qualifying", "sprint", "qualifying", "race"])

    def is_candidate(self, title: str, source: dict) -> bool:
        normalized = normalize(title)
        years = re.findall(r"(?<!\d)(20\d\d)(?!\d)", title)
        if years and self.season_id not in years:
            return False
        if any(contains_phrase(normalized, x) for x in EXCLUDED):
            return False
        if source.get("require_keywords", True) and not any(contains_phrase(normalized, k) for k in self.keywords):
            return False
        return any(s in self.session_ids for s in title_sessions(title))

    passes_title_filter = is_candidate

    def match(self, title: str, published: str) -> list:
        published_at = parse_time(published)
        best = None
        for session_id in title_sessions(title):
            for event in self.events:
                for session in event["sessions"]:
                    if session["id"] != session_id:
                        continue
                    start = parse_time(session["start"])
                    if start - WINDOW_BEFORE <= published_at <= start + WINDOW_AFTER:
                        distance = abs((published_at - start).total_seconds())
                        if best is None or distance < best[0]:
                            best = (distance, event["id"], session_id)
        return [(best[1], best[2])] if best else []
