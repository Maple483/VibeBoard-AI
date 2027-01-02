import json
import re
from dataclasses import dataclass
from time import monotonic, sleep
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlparse
from urllib.request import Request, urlopen

PAGE_SIZE = 40
AIC = "https://api.artic.edu/api/v1"
MET = "https://collectionapi.metmuseum.org/public/collection"
CMA = "https://openaccess-api.clevelandart.org/api/artworks/"
SOURCES = ("aic", "met", "cma")
DEFAULT_QUERIES = ("landscape", "portrait", "still life", "architecture", "watercolor", "drawing")
HEADERS = {"User-Agent": "VibeBoardAI/1.0 (public-domain artwork importer)"}


@dataclass(frozen=True)
class Artwork:
    source: str
    source_id: int | str
    title: str
    artist: str
    medium: str
    category: str
    attribution: str
    source_url: str
    original_url: str
    preview_url: str
    license: str = "CC0 1.0"
    styles: tuple[str, ...] = ()
    subjects: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()


def category_for(title, subject_hint=""):
    text = f"{title} {subject_hint}".casefold()
    terms = (
        ("Still Life", r"\bstill life\b"),
        ("Portraits", r"\b(portrait|self portrait|head of)\b"),
        ("Architecture", r"\b(architecture|architectural|buildings?|temples?|church|cathedral)\b"),
        ("Nature", r"\b(landscapes?|mountains?|lakes?|forests?|rivers?|gardens?|trees)\b"),
    )
    return next((category for category, pattern in terms if re.search(pattern, text)), "Fine Art")


def clean(text, default):
    return text.strip() if isinstance(text, str) and text.strip() else default


def secure_url(url, hostname):
    if not isinstance(url, str):
        return None
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.netloc != hostname:
        return None
    return parsed._replace(path=quote(parsed.path, safe="/%")).geturl()


def positive_id(value):
    return type(value) is int and value > 0


def from_aic(row, hint=""):
    image_id = row.get("image_id")
    if row.get("is_public_domain") is not True or not positive_id(row.get("id")):
        return None
    if not isinstance(image_id, str) or not re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", image_id):
        return None
    title = clean(row.get("title"), "Untitled")
    base = f"https://www.artic.edu/iiif/2/{image_id}/full/"
    return Artwork("aic", row["id"], title, clean(row.get("artist_title") or row.get("artist_display"), "Artist unknown"),
                   clean(row.get("medium_display"), "Unknown medium"),
                   category_for(title, hint),
                   "Art Institute of Chicago", f"https://www.artic.edu/artworks/{row['id']}",
                   base + "full/0/default.jpg", base + "843,/0/default.jpg")


def from_met(row, hint=""):
    if row.get("isPublicDomain") is not True or not positive_id(row.get("objectID")):
        return None
    original = secure_url(row.get("primaryImage"), "images.metmuseum.org")
    preview = secure_url(row.get("primaryImageSmall"), "images.metmuseum.org") or original
    if not preview:
        return None
    source_id = row["objectID"]
    title = clean(row.get("title"), "Untitled")
    return Artwork("met", source_id, title, clean(row.get("artistDisplayName"), "Artist unknown"),
                   clean(row.get("medium"), "Unknown medium"), category_for(title, hint),
                   "The Metropolitan Museum of Art", f"https://www.metmuseum.org/art/collection/search/{source_id}",
                   original or preview, preview)


def from_cma(row, hint=""):
    if row.get("share_license_status") != "CC0" or not positive_id(row.get("id")):
        return None
    images = row.get("images") or {}
    host = "openaccess-cdn.clevelandart.org"
    preview = secure_url((images.get("web") or {}).get("url"), host)
    original = secure_url((images.get("print") or {}).get("url"), host) or preview
    page = secure_url(row.get("url"), "clevelandart.org") or secure_url(row.get("url"), "www.clevelandart.org")
    if not preview or not page:
        return None
    artist = ", ".join(dict.fromkeys(
        entry["name"] for entry in (row.get("creators") or []) if entry.get("name")
    ))
    title = clean(row.get("title"), "Untitled")
    return Artwork("cma", row["id"], title, artist or "Artist unknown",
                   clean(row.get("technique"), "Unknown medium"), category_for(title, hint or ""),
                   "Cleveland Museum of Art", page, original, preview)


class MuseumClient:
    def __init__(self, interval=0.4):
        self.interval = interval
        self.next_request = 0

    def read(self, url, max_bytes):
        for attempt in range(3):
            sleep(max(0, self.next_request - monotonic()))
            self.next_request = monotonic() + self.interval
            try:
                request = Request(url, headers=HEADERS)
                with urlopen(request, timeout=20) as response:
                    content = response.read(max_bytes + 1)
                    if len(content) > max_bytes:
                        raise ValueError("Museum response exceeded the download size limit.")
                    return content
            except HTTPError as error:
                with error:
                    retry_after = error.headers.get("Retry-After", "")
                    if error.code not in (429, 500, 502, 503, 504) or attempt == 2:
                        raise
                if retry_after:
                    # An HTTP date or a long requested delay ends this run; resume later.
                    if not retry_after.isdigit() or int(retry_after) > 20:
                        raise
                    sleep(int(retry_after))
                else:
                    sleep(2 ** (attempt + 1))
            except (URLError, TimeoutError):
                if attempt == 2:
                    raise
                sleep(2 ** attempt)

    def json(self, url, **params):
        suffix = "?" + urlencode(params) if params else ""
        return json.loads(self.read(url + suffix, max_bytes=5_000_000))

    def records(self, source, query, known):
        if source == "aic":
            fields = "id,title,artist_title,artist_display,medium_display,is_public_domain,image_id"
            for page in range(1, 26):
                result = self.json(f"{AIC}/artworks/search", q=query, page=page, limit=PAGE_SIZE, fields=fields,
                                   **{"query[term][is_public_domain]": "true"})
                for row in result["data"]:
                    if row.get("id") not in known:
                        yield from_aic(row, query)
                if page >= result["pagination"]["total_pages"]:
                    return
        elif source == "cma":
            limit = 50
            for offset in range(0, 10_000, limit):
                options = {"limit": limit, "cc0": "", "has_image": 1}
                if offset:
                    options["skip"] = offset
                if query:
                    options["q"] = query
                result = self.json(CMA, **options)
                for row in result["data"]:
                    if row.get("id") not in known:
                        yield from_cma(row, query)
                if not result["data"] or offset + limit >= result["info"]["total"]:
                    return
        else:
            limit = 100
            for offset in range(0, 10_000, limit):
                options = {"q": query, "hasImages": "true", "limit": limit}
                if offset:
                    options["offset"] = offset
                result = self.json(f"{MET}/v1.1/search", **options)
                for source_id in result.get("objectIDs") or []:
                    if positive_id(source_id) and source_id not in known:
                        try:
                            yield from_met(self.json(f"{MET}/v1/objects/{source_id}"), query)
                        except HTTPError as error:
                            if error.code not in (403, 404):
                                raise
                if offset + limit >= result["total"]:
                    return
