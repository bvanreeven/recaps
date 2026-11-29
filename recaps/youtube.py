from __future__ import annotations

import itertools
import json
import os
import urllib.parse

from .common import DATA_DIR, format_time, http_get, load_json, now_utc, parse_time, save_json

API_URL = "https://www.googleapis.com/youtube/v3/"
REGION = "NL"
STOP_AFTER_KNOWN = 30


class ChannelCache:
    def __init__(self, key: str, youtube_id: str):
        self.key = key
        self.youtube_id = youtube_id
        self.path = DATA_DIR / "youtube" / f"{key}.json"
        self.videos = load_json(self.path, {"videos": {}})["videos"]

    def save(self) -> None:
        save_json(self.path, {"channel": self.youtube_id, "videos": self.videos})

    def refresh_listing(self, max_items: int, full: bool = False) -> int:
        new = {}
        known_in_a_row = 0
        for item in itertools.islice(uploads(self.youtube_id), max_items):
            if "videoPublishedAt" not in item["contentDetails"]:
                continue
            video_id, title = item["contentDetails"]["videoId"], item["snippet"]["title"]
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
            try:
                video.update(fetch_metadata(video_id))
                video.pop("meta_error", None)
            except Exception as e:
                video["meta_error"] = str(e)[:200]
        return video


def api(resource: str, **params) -> dict:
    key = os.environ.get("YOUTUBE_API_KEY")
    if not key:
        raise RuntimeError("YOUTUBE_API_KEY is not set")
    url = f"{API_URL}{resource}?{urllib.parse.urlencode(params)}"
    return json.loads(http_get(url, {"Accept": "application/json", "X-Goog-Api-Key": key}))


def uploads(channel_id: str):
    params = {"part": "snippet,contentDetails", "playlistId": "UULF" + channel_id[2:], "maxResults": 50}
    while True:
        page = api("playlistItems", **params)
        yield from page["items"]
        if "nextPageToken" not in page:
            return
        params["pageToken"] = page["nextPageToken"]


def fetch_metadata(video_id: str) -> dict:
    items = api("videos", part="snippet,contentDetails,status", id=video_id)["items"]
    if not items:
        raise RuntimeError("video not found")
    video = items[0]
    return {
        "published": format_time(parse_time(video["snippet"]["publishedAt"])),
        "playable": viewable(video),
    }


def viewable(video: dict) -> bool:
    status = video["status"]
    region = video["contentDetails"].get("regionRestriction", {})
    return (
        status.get("privacyStatus") in ("public", "unlisted")
        and status.get("uploadStatus") not in ("deleted", "failed", "rejected")
        and REGION in region.get("allowed", [REGION])
        and REGION not in region.get("blocked", [])
    )
