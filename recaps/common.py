from __future__ import annotations

import gzip
import http.client
import json
import re
import time
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"
DATA_DIR = ROOT / "data"
SITE_SRC = ROOT / "site_src"
OUTPUT_DIR = ROOT / "docs"

USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"


def load_yaml(name: str) -> dict:
    with open(CONFIG_DIR / name, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_json(path: Path, default):
    if not path.exists():
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write("\n")
    tmp.replace(path)


def http_get(url: str, headers: dict | None = None, retries: int = 3, timeout: int = 30) -> str:
    return http_get_bytes(url, headers, retries, timeout).decode("utf-8")


def http_get_bytes(url: str, headers: dict | None = None, retries: int = 3, timeout: int = 30) -> bytes:
    request_headers = {"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"}
    request_headers.update(headers or {})
    last_error = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=request_headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = resp.read()
                if resp.headers.get("Content-Encoding") == "gzip":
                    body = gzip.decompress(body)
                return body
        except (urllib.error.URLError, http.client.HTTPException, TimeoutError, ConnectionError) as e:
            last_error = e
            if isinstance(e, urllib.error.HTTPError) and e.code < 500 and e.code != 429:
                break
            time.sleep(2 ** attempt)
    raise RuntimeError(f"GET {url} failed: {last_error}")


def http_get_json(url: str):
    return json.loads(http_get(url, {"Accept": "application/json"}))


def parse_time(value: str) -> datetime:
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    if re.search(r"T\d\d:\d\d\+", value):
        value = value.replace("+", ":00+", 1)
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def format_time(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def strip_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).replace("ø", "o").replace("Ø", "O")


def normalize(text: str) -> str:
    text = strip_accents(text).lower()
    text = re.sub(r"[^a-z0-9/]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def contains_phrase(normalized_text: str, phrase: str) -> bool:
    return re.search(r"(?<![a-z0-9])" + re.escape(normalize(phrase)) + r"(?![a-z0-9])", normalized_text) is not None
