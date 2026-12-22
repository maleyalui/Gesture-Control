"""Update notice"""

import json
import threading
import urllib.request
from urllib.parse import urlparse

from config import APP_NAME, APP_VERSION, UPDATE_URL

def parse_version(text):
    parts = []

    for p in str(text).strip().lstrip("vV").split("."):
        if not p.isdigit():
            raise ValueError("bad version")
        parts.append(int(p))
    return tuple(parts + [0] * (3 - len(parts)))

def is_newer(latest, current=APP_VERSION):
    try:
        return parse_version(latest) > parse_version(current)
    except ValueError:
        return False
    
def _safe_url(url):
    u = urlparse(str(url))
    return u.scheme == "https" and bool(u.hostname) and not u.username

def parse_update(raw: bytes, current=APP_VERSION):
    """REturns when a newer version exists else None."""
    try:
        data = json.loads(raw.decode("utf-8"))
        latest, url = data["latest"], data["url"]
    except (ValueError, KeyError, TypeError, AttributeError):
        return None

    if not is_newer(latest, current) or not _safe_url(url):
        return None
    return {"version": str(latest), "url": str(url),
           "notes":str(data.get("notes", ""))[:200]}

def fetch_update(url=UPDATE_URL, timeout=6):
    if not url or not _safe_url(url):
        return None

    req = urllib.request.Request(url, headers={"User-Agent": f"Wavvy/{APP_VERSION}"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return parse_update(r.read(20000))

def check_in_background(callback, url=UPDATE_URL):
    """runs the checks off the UI thread. callbaks(info) only if there is an update."""

    def run():
            try:
                info = fetch_update(url)
            except Exception:
                return

            if info:
                callback(info)
    if url:
        threading.Thread(target=run, daemon=True).start()