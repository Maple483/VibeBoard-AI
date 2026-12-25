import json
import re
from time import monotonic
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .cache import SearchCache
from .matching import Video

VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
API_BASE = "https://www.googleapis.com/youtube/v3/"
QUOTA_REASONS = {"quotaExceeded", "dailyLimitExceeded", "rateLimitExceeded", "userRateLimitExceeded"}
KEY_PLACEHOLDER = "your_youtube_api_key_here"


class YouTubeUnavailable(Exception):
    def __init__(self, *, cooldown=60):
        self.cooldown = cooldown
        super().__init__("YouTube search is temporarily unavailable.")


def _fetch(resource, params, api_key):
    request = Request(API_BASE + resource + "?" + urlencode(params), headers={"Accept": "application/json"})
    request.add_unredirected_header("X-Goog-Api-Key", api_key)
    try:
        with urlopen(request, timeout=5) as result:
            payload = json.load(result)
    except HTTPError as error:
        with error:
            try:
                details = json.load(error).get("error", {}).get("errors", [])
                reasons = {item.get("reason") for item in details}
            except (OSError, ValueError, AttributeError, TypeError):
                reasons = set()
        wait = 15 * 60 if error.code in (403, 429) or reasons & QUOTA_REASONS else 60
        raise YouTubeUnavailable(cooldown=wait) from None
    except (URLError, OSError, ValueError):
        raise YouTubeUnavailable() from None
    if not isinstance(payload, dict) or "error" in payload or not isinstance(payload.get("items"), list):
        raise YouTubeUnavailable()
    return payload["items"]


def _video(item):
    snippet = item.get("snippet", {})
    status = item.get("status", {})
    if status.get("privacyStatus") != "public" or status.get("uploadStatus", "processed") != "processed":
        return None
    if snippet.get("liveBroadcastContent", "none") != "none":
        return None
    title, channel = snippet.get("title"), snippet.get("channelTitle")
    if not title or not channel:
        return None
    thumbs = snippet.get("thumbnails", {})
    thumbnail = next((thumbs[size]["url"] for size in ("medium", "high", "default")
                      if thumbs.get(size, {}).get("url", "").startswith("https://i.ytimg.com/")), None)
    if not thumbnail:
        return None
    return Video(item["id"], title, channel, thumbnail, snippet.get("description") or "")


class YouTubeSearch:
    def __init__(self, api_key, *, fetch=_fetch, clock=monotonic, cache=None):
        key = (api_key or "").strip()
        self.api_key = key if key != KEY_PLACEHOLDER else ""
        self.fetch = fetch
        self.clock = clock
        self.cache = cache if cache is not None else SearchCache(clock=clock)
        self.retry_after = 0

    @property
    def configured(self):
        return bool(self.api_key)

    def search(self, query):
        return self.cache.get_or_load(query, lambda: self._uncached(query))

    def _uncached(self, query):
        if self.clock() < self.retry_after:
            raise YouTubeUnavailable()
        try:
            search = self.fetch("search", {
                "part": "snippet", "type": "video", "order": "relevance", "q": query,
                "maxResults": 8, "safeSearch": "moderate",
                "fields": "items(id/videoId)",
            }, self.api_key)
            ids = list(dict.fromkeys(
                row["id"]["videoId"] for row in search
                if VIDEO_ID.fullmatch(row.get("id", {}).get("videoId", ""))
            ))
            if not ids:
                return ()
            details = self.fetch("videos", {
                "part": "snippet,status", "id": ",".join(ids),
                "fields": "items(id,snippet(title,channelTitle,description,thumbnails,liveBroadcastContent),status(privacyStatus,uploadStatus))",
            }, self.api_key)
            by_id = {row["id"]: _video(row) for row in details if row.get("id") in ids}
            return tuple(by_id[video_id] for video_id in ids if by_id.get(video_id))
        except (YouTubeUnavailable, AttributeError, KeyError, TypeError) as error:
            cooldown = error.cooldown if isinstance(error, YouTubeUnavailable) else 60
            self.retry_after = self.clock() + cooldown
            raise YouTubeUnavailable(cooldown=cooldown) from None
