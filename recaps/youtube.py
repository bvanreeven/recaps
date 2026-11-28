from __future__ import annotations

import itertools
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from .common import USER_AGENT, DATA_DIR, format_time, http_get, load_json, now_utc, parse_time, save_json

WATCH_HEADERS = {"Cookie": "SOCS=CAI; CONSENT=YES+1", "Accept-Language": "nl-NL,nl;q=0.9"}
STOP_AFTER_KNOWN = 30
PLAYER_CLIENT_VERSION = "2.20251101.00.00"


class ChannelCache:
    def __init__(self, key: str, youtube_id: str):
        self.key = key
        self.youtube_id = youtube_id
        self.path = DATA_DIR / "youtube" / f"{key}.json"
        self.videos = load_json(self.path, {"videos": {}})["videos"]

    def save(self) -> None:
        save_json(self.path, {"channel": self.youtube_id, "videos": self.videos})

    def refresh_listing(self, max_items: int, full: bool = False) -> int:
        from yt_dlp import YoutubeDL

        url = f"https://www.youtube.com/channel/{self.youtube_id}/videos"
        options = {"extract_flat": "in_playlist", "lazy_playlist": True, "quiet": True, "no_warnings": True}
        new = {}
        known_in_a_row = 0
        with YoutubeDL(options) as ydl:
            info = ydl.extract_info(url, download=False, process=False)
            for entry in itertools.islice(info["entries"], max_items):
                video_id, title = entry.get("id"), entry.get("title")
                if not video_id or not title:
                    continue
                if video_id in self.videos:
                    self.videos[video_id]["title"] = title
                    known_in_a_row += 1
                    if not full and known_in_a_row >= STOP_AFTER_KNOWN:
                        break
                    continue
                known_in_a_row = 0
                new[video_id] = {"title": title, "listed": format_time(now_utc())}
        if new:
            self.videos = {**new, **self.videos}
        return len(new)

    def ensure_metadata(self, video_id: str) -> dict:
        video = self.videos[video_id]
        if "published" not in video or video.get("meta_error"):
            for attempt in range(3):
                try:
                    video.update(fetch_watch_metadata(video_id))
                    video.pop("meta_error", None)
                    break
                except Exception as e:
                    video["meta_error"] = str(e)[:200]
                    time.sleep(1 + 2 * attempt)
            time.sleep(0.05)
        return video


def fetch_watch_metadata(video_id: str) -> dict:
    player = _player_response(video_id)
    microformat = player.get("microformat", {}).get("playerMicroformatRenderer", {})
    published = microformat.get("publishDate") or microformat.get("uploadDate")
    length = player.get("videoDetails", {}).get("lengthSeconds")
    if not published:
        return _fetch_from_watch_page(video_id)
    return {
        "published": format_time(parse_time(published)),
        "playable": _oembed_status(video_id) in (200, 401),
        "duration": int(length) if length else None,
    }


def _player_response(video_id: str) -> dict:
    body = json.dumps({
        "context": {"client": {"clientName": "WEB", "clientVersion": PLAYER_CLIENT_VERSION, "hl": "nl", "gl": "NL"}},
        "videoId": video_id,
    }).encode()
    req = urllib.request.Request(
        "https://www.youtube.com/youtubei/v1/player?prettyPrint=false",
        data=body,
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT, **WATCH_HEADERS},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _oembed_status(video_id: str) -> int:
    url = "https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote(f"https://www.youtube.com/watch?v={video_id}")
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}), timeout=30) as resp:
            return resp.status
    except urllib.error.HTTPError as e:
        return e.code


def _fetch_from_watch_page(video_id: str) -> dict:
    html = http_get(f"https://www.youtube.com/watch?v={video_id}", WATCH_HEADERS)
    published = re.search(r'"publishDate":"([^"]+)"', html) or re.search(r'"uploadDate":"([^"]+)"', html)
    if not published:
        raise RuntimeError("no publishDate on watch page")
    status = re.search(r'"playabilityStatus":\{"status":"([A-Z_]+)"', html)
    length = re.search(r'"lengthSeconds":"(\d+)"', html)
    return {
        "published": format_time(parse_time(published.group(1))),
        "playable": (status.group(1) if status else "OK") == "OK",
        "duration": int(length.group(1)) if length else None,
    }
