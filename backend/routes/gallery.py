from collections import OrderedDict, defaultdict
from threading import Lock
from time import monotonic
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query, Request, Response

from ..database import database
from ..identity import current_user_id
from .images import IMAGE_SELECT, image_data, list_images

router = APIRouter()
SESSION_SECONDS = 60 * 60
MAX_SESSIONS = 64


class GallerySessions:
    def __init__(self):
        self.sessions = OrderedDict()
        self.lock = Lock()

    def create(self, style, query, ids):
        token = uuid4().hex
        with self.lock:
            self.sessions[token] = (monotonic(), current_user_id(), style, query, ids)
            if len(self.sessions) > MAX_SESSIONS:
                self.sessions.popitem(last=False)
        return token

    def resume(self, token, style, query):
        with self.lock:
            saved = self.sessions.get(token)
            now = monotonic()
            if saved is None or now - saved[0] >= SESSION_SECONDS:
                self.sessions.pop(token, None)
                raise HTTPException(410, "This gallery session expired. Reload the gallery to continue.")
            _, owner, previous_style, previous_query, ids = saved
            if owner != current_user_id():
                raise HTTPException(410, "This gallery session expired. Reload the gallery to continue.")
            if (style, query) != (previous_style, previous_query):
                raise HTTPException(400, "This cursor belongs to a different gallery or search.")
            self.sessions[token] = (now, owner, style, query, ids)
            self.sessions.move_to_end(token)
            return ids


def unique_artworks(images, fingerprints):
    # Track exact copies by either asset URL or a stored content fingerprint.
    # Join overlapping matches and keep the highest-ranked result in each group.
    first_seen = {}
    parents = list(range(len(images)))

    def root(index):
        while parents[index] != index:
            parents[index] = parents[parents[index]]
            index = parents[index]
        return index

    for index, image in enumerate(images):
        keys = [("asset", image[field]) for field in ("url", "original_url") if image[field]]
        keys.extend(("bytes", value) for value in fingerprints.get(image["id"], ()) if value)
        for key in keys:
            previous, current = root(first_seen.setdefault(key, index)), root(index)
            parents[max(previous, current)] = min(previous, current)
    return [image for index, image in enumerate(images) if root(index) == index]


def all_gallery(request, query):
    images = list_images(request, q=query, ranked=True, depth_mix=True, supported_only=True)
    if len(images) < 2:
        return images
    with database() as db:
        fingerprints = defaultdict(set)
        for image_id, fingerprint in db.execute("""
            SELECT image_id, image_fingerprint FROM image_embeddings
            UNION ALL
            SELECT image_id, sha256 FROM artwork_imports
        """):
            fingerprints[image_id].add(fingerprint)
    return unique_artworks(images, fingerprints)


@router.get("/gallery")
def gallery(request: Request, response: Response, style: str = Query("", max_length=80),
            q: str = Query("", max_length=120), limit: int = Query(10, ge=1, le=30),
            cursor: str = Query("", max_length=60)):
    response.headers["Cache-Control"] = "no-store"
    if style.strip().casefold() in ("", "all"):
        if cursor:
            raise HTTPException(400, "The All gallery has a single collection.")
        return {"images": all_gallery(request, q),
                "next_cursor": None}
    sessions = request.app.state.gallery_sessions
    if cursor:
        token, _, index = cursor.partition(":")
        if not (index.isascii() and index.isdecimal()):
            raise HTTPException(400, "Invalid gallery cursor.")
        offset = int(index)
        ids = sessions.resume(token, style, q)
    else:
        offset = 0
        images = list_images(request, q=q, style=style, ranked=True, depth_mix=True)
        ids = tuple(image["id"] for image in images)
        token = sessions.create(style, q, ids) if len(ids) > limit else ""
    page_ids = ids[offset:offset + limit]
    by_id = {}
    if page_ids:
        placeholders = ", ".join("?" for _ in page_ids)
        with database() as db:
            rows = db.execute(IMAGE_SELECT + f" WHERE i.id IN ({placeholders})", (current_user_id(), *page_ids))
            by_id = {row["id"]: image_data(row) for row in rows}
    next_offset = offset + len(page_ids)
    return {"images": [by_id[image_id] for image_id in page_ids if image_id in by_id],
            "next_cursor": f"{token}:{next_offset}" if next_offset < len(ids) else None}
