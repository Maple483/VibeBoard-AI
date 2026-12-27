import json

from fastapi import APIRouter, HTTPException, Query

from ..artwork.metadata import ART_STYLES, SUBJECTS, concepts, words
from ..artwork.search import metadata_match, semantic_results
from ..database import DEMO_USER, database
from ..recommendations.catalog import read_embeddings
from ..recommendations.events import record_event
from ..schemas import InterestUpdate
from ..seed import CATEGORIES

router = APIRouter()

IMAGE_COLUMNS = """
    i.*, EXISTS (
        SELECT 1 FROM likes WHERE user_id = ? AND image_id = i.id
    ) AS liked
"""
IMAGE_SELECT = f"SELECT {IMAGE_COLUMNS} FROM images i"


def image_data(row):
    image = dict(row)
    image["liked"] = bool(image["liked"])
    for field in ("styles", "subjects", "tags"):
        image[field] = json.loads(image[field])
    return image


@router.get("/images")
def images(q: str = Query("", max_length=120), category: str = "", personalized: bool = False,
           style: str = Query("", max_length=80)):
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
            ) ORDER BY i.position
        """, (DEMO_USER, category, category, personalized, DEMO_USER, DEMO_USER))
        candidates = [image_data(row) for row in rows]
        if selected_style:
            candidates = [image for image in candidates if selected_style in image["styles"]]
        if not query:
            return candidates
        matches = [image for image in candidates if metadata_match(image, query)]
        if matches or not candidates or not concepts(query, SUBJECTS):
            return matches
        embeddings = read_embeddings(db)
    return semantic_results(query, candidates, embeddings)


@router.get("/likes")
def liked_images():
    with database() as db:
        rows = db.execute(IMAGE_SELECT + """
            JOIN likes l ON l.image_id = i.id WHERE l.user_id = ? ORDER BY l.rowid DESC
        """, (DEMO_USER, DEMO_USER))
        return [image_data(row) for row in rows]


@router.get("/interests")
def get_interests():
    with database() as db:
        selected = {row["category"] for row in db.execute(
            "SELECT category FROM interests WHERE user_id = ?", (DEMO_USER,)
        )}
        user = db.execute("SELECT onboarded FROM users WHERE id = ?", (DEMO_USER,)).fetchone()
        covers = {}
        for row in db.execute("SELECT category, url FROM images ORDER BY position, id"):
            covers.setdefault(row["category"], row["url"])
    return {"available": [c for c in CATEGORIES if c in covers or c in selected],
            "selected": [c for c in CATEGORIES if c in selected], "covers": covers,
            "onboarded": bool(user["onboarded"])}


@router.put("/interests")
def update_interests(update: InterestUpdate):
    with database() as db:
        db.execute("DELETE FROM interests WHERE user_id = ?", (DEMO_USER,))
        db.executemany("INSERT INTO interests VALUES (?, ?)",
                       [(DEMO_USER, category) for category in update.categories])
        db.execute("UPDATE users SET onboarded = 1 WHERE id = ?", (DEMO_USER,))
    return get_interests()


def require_image(db, image_id):
    if db.execute("SELECT 1 FROM images WHERE id = ?", (image_id,)).fetchone() is None:
        raise HTTPException(404, "Image not found.")


@router.put("/images/{image_id}/like")
def like_image(image_id: int):
    with database() as db:
        require_image(db, image_id)
        result = db.execute("INSERT OR IGNORE INTO likes VALUES (?, ?)", (DEMO_USER, image_id))
        if result.rowcount:
            record_event(db, DEMO_USER, image_id, "like")
    return {"liked": True}


@router.delete("/images/{image_id}/like")
def unlike_image(image_id: int):
    with database() as db:
        require_image(db, image_id)
        result = db.execute("DELETE FROM likes WHERE user_id = ? AND image_id = ?", (DEMO_USER, image_id))
        if result.rowcount:
            record_event(db, DEMO_USER, image_id, "unlike")
    return {"liked": False}
