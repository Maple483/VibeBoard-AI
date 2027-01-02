import json
from time import time

from fastapi import APIRouter, HTTPException, Query, Request

from ..artwork.metadata import ART_STYLES, DISCOVERY_STYLES, PHOTO_MEDIA, concepts, words
from ..artwork.search import metadata_match, semantic_results
from ..database import database
from ..identity import current_user_id
from ..recommendations.catalog import read_embeddings
from ..recommendations.events import read_history, record_event
from ..recommendations.ranking import rank_images
from ..recommendations.settings import DAY, DEFAULTS
from ..recommendations.training_consent import training_scope
from ..schemas import InterestUpdate, StyleInterestUpdate
from ..seed import CATEGORIES

router = APIRouter()

IMAGE_COLUMNS = """
    i.*, EXISTS (
        SELECT 1 FROM likes WHERE user_id = ? AND image_id = i.id
    ) AS liked, (SELECT COUNT(DISTINCT user_id) FROM likes WHERE image_id = i.id) AS like_count
"""
IMAGE_SELECT = f"SELECT {IMAGE_COLUMNS} FROM images i"


def image_data(row):
    image = dict(row)
    image["liked"] = bool(image["liked"])
    for field in ("styles", "subjects", "tags"):
        image[field] = json.loads(image[field])
    return image


@router.get("/images")
def images(request: Request, q: str = Query("", max_length=120), category: str = "", personalized: bool = False,
           style: str = Query("", max_length=80), ranked: bool = False):
    return list_images(request, q, category, personalized, style, ranked)


def list_images(request, q="", category="", personalized=False, style="", ranked=False, depth_mix=False, supported_only=False):
    query = " ".join(words(q))
    style_key = style.strip().casefold()
    selected_style = next((name for name in ART_STYLES if name.casefold() == style_key), None)
    if selected_style is None and style_key not in ("", "all"):
        return []
    with database() as db:
        rows = db.execute(IMAGE_SELECT + """
            WHERE (? = '' OR i.category = ?) AND (
                NOT ? OR i.category IN (SELECT category FROM interests WHERE user_id = ?)
                OR NOT EXISTS (SELECT 1 FROM interests WHERE user_id = ?)
            ) ORDER BY i.position, i.id
        """, (current_user_id(), category, category, personalized, current_user_id(), current_user_id()))
        catalog = [image_data(row) for row in rows]
        candidates = catalog
        if supported_only:
            candidates = [
                image for image in candidates
                if (ART_STYLES if query else DISCOVERY_STYLES).keys() & set(image["styles"])
                and not concepts(image["medium"], {"photograph": PHOTO_MEDIA})
            ]
        if selected_style:
            candidates = [image for image in candidates if selected_style in image["styles"]]
        if not query and ranked:
            now = time()
            embeddings = read_embeddings(db)
            scope = training_scope(db)
            history = read_history(db, current_user_id(), now - DEFAULTS.history_days * DAY, now)
            styles = selected_styles(db)
            categories = {row["category"] for row in db.execute(
                "SELECT category FROM interests WHERE user_id = ?", (current_user_id(),)
            )}
        elif not query:
            return candidates
        else:
            matches = [image for image in candidates if metadata_match(image, query)]
            if matches or not candidates:
                return matches
            embeddings = read_embeddings(db)
    if query:
        return semantic_results(query, candidates, embeddings)
    scores, source = request.app.state.learned_recommender.score(
        catalog, embeddings, history, categories, now, category=category, scope=scope
    )
    return rank_images(catalog, embeddings, history, categories, now, len(candidates),
                       styles=styles, candidate_ids={image["id"] for image in candidates},
                       learned_scores=scores, learned_source=source, browse=True, depth_mix=depth_mix)


@router.get("/likes")
def liked_images():
    with database() as db:
        rows = db.execute(IMAGE_SELECT + """
            JOIN likes l ON l.image_id = i.id WHERE l.user_id = ? ORDER BY l.rowid DESC
        """, (current_user_id(), current_user_id()))
        return [image_data(row) for row in rows]


def selected_styles(db):
    return {row["style"] for row in db.execute(
        "SELECT style FROM style_interests WHERE user_id = ?", (current_user_id(),)
    ) if row["style"] in DISCOVERY_STYLES}


@router.put("/style-interests")
def update_style_interests(update: StyleInterestUpdate):
    with database() as db:
        placeholders = ", ".join("?" for _ in DISCOVERY_STYLES)
        db.execute(f"DELETE FROM style_interests WHERE user_id = ? AND style IN ({placeholders})",
                   (current_user_id(), *DISCOVERY_STYLES))
        db.executemany("INSERT INTO style_interests VALUES (?, ?)", [(current_user_id(), style) for style in update.styles])
        db.execute("UPDATE users SET onboarded = 1 WHERE id = ?", (current_user_id(),))
    return get_interests()


@router.get("/interests")
def get_interests():
    with database() as db:
        selected = {row["category"] for row in db.execute(
            "SELECT category FROM interests WHERE user_id = ?", (current_user_id(),)
        )}
        styles = selected_styles(db)
        user = db.execute("SELECT onboarded, name FROM users WHERE id = ?", (current_user_id(),)).fetchone()
        covers = {}
        for row in db.execute("SELECT category, url FROM images ORDER BY position, id"):
            covers.setdefault(row["category"], row["url"])
    return {"available": [c for c in CATEGORIES if c in covers or c in selected],
            "selected": [c for c in CATEGORIES if c in selected], "covers": covers,
            "styles": [style for style in DISCOVERY_STYLES if style in styles],
            "onboarded": bool(user["onboarded"]), "profile_name": user["name"]}


@router.put("/interests")
def update_interests(update: InterestUpdate):
    with database() as db:
        db.execute("DELETE FROM interests WHERE user_id = ?", (current_user_id(),))
        db.executemany("INSERT INTO interests VALUES (?, ?)",
                       [(current_user_id(), category) for category in update.categories])
        db.execute("UPDATE users SET onboarded = 1 WHERE id = ?", (current_user_id(),))
    return get_interests()


def require_image(db, image_id):
    if db.execute("SELECT 1 FROM images WHERE id = ?", (image_id,)).fetchone() is None:
        raise HTTPException(404, "Image not found.")


def set_like(image_id, liked):
    user_id = current_user_id()
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        require_image(db, image_id)
        if liked:
            result = db.execute("INSERT OR IGNORE INTO likes VALUES (?, ?)", (user_id, image_id))
        else:
            result = db.execute("DELETE FROM likes WHERE user_id = ? AND image_id = ?", (user_id, image_id))
        if result.rowcount:
            record_event(db, user_id, image_id, "like" if liked else "unlike")
        total = db.execute("SELECT COUNT(DISTINCT user_id) FROM likes WHERE image_id = ?", (image_id,)).fetchone()[0]
    return {"liked": liked, "like_count": total}


@router.put("/images/{image_id}/like")
def like_image(image_id: int):
    return set_like(image_id, True)


@router.delete("/images/{image_id}/like")
def unlike_image(image_id: int):
    return set_like(image_id, False)
