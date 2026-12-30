from typing import Annotated

import numpy as np
from fastapi import APIRouter, HTTPException, Path, Query, Response

from ..database import database
from ..identity import current_user_id
from ..image_ai.regions import Region, encode_region, local_artwork_bytes, rank_regions, region_pixels
from ..image_ai.settings import MODEL_NAME, MODEL_REVISION, TAG_SET_ID
from ..image_ai.vectors import cosine_scores, decode_vector
from .images import IMAGE_COLUMNS, IMAGE_SELECT, image_data, require_image

router = APIRouter(prefix="/images")
ImageId = Annotated[int, Path(ge=1, le=2**63 - 1)]

MODEL_FILTER = "e.model_name = ? AND e.model_revision = ?"


def read_image_detail(db, image_id):
    db.execute("BEGIN")
    image = db.execute(IMAGE_SELECT + " WHERE i.id = ?", (current_user_id(), image_id)).fetchone()
    if image is None:
        raise HTTPException(404, "Image not found.")
    embedding = db.execute(
        f"SELECT tag_set_id FROM image_embeddings e WHERE e.image_id = ? AND {MODEL_FILTER}",
        (image_id, MODEL_NAME, MODEL_REVISION),
    ).fetchone()
    tags = []
    if embedding and embedding["tag_set_id"] == TAG_SET_ID:
        tags = [dict(tag) for tag in db.execute("""
            SELECT tag, score FROM image_ai_tags WHERE image_id = ? ORDER BY score DESC, tag
        """, (image_id,))]
    details = db.execute("SELECT description, published_at FROM community_artworks WHERE image_id = ?",
                         (image_id,)).fetchone()
    return {**image_data(image), **(dict(details) if details else {}),
            "ai_tags": tags, "embedding_ready": embedding is not None}


@router.get("/{image_id}")
def image_detail(image_id: ImageId):
    with database() as db:
        return read_image_detail(db, image_id)


@router.get("/{image_id}/similar")
def similar_images(image_id: ImageId, limit: int = Query(6, ge=1, le=50)):
    with database() as db:
        require_image(db, image_id)
        rows = db.execute(f"""
            SELECT {IMAGE_COLUMNS}, e.vector FROM images i
            JOIN image_embeddings e ON e.image_id = i.id
            WHERE {MODEL_FILTER} ORDER BY i.position, i.id
        """, (current_user_id(), MODEL_NAME, MODEL_REVISION)).fetchall()

    query = next((decode_vector(row["vector"]) for row in rows if row["id"] == image_id), None)
    candidates = [row for row in rows if row["id"] != image_id]
    if query is None or not candidates:
        return []
    matrix = np.stack([decode_vector(row["vector"]) for row in candidates])
    scores = cosine_scores(matrix, query)
    ranking = np.argsort(-scores, kind="stable")[:limit]
    results = []
    for index in ranking:
        image = image_data(candidates[index])
        del image["vector"]
        results.append({**image, "similarity": float(scores[index])})
    return results

@router.post("/{image_id}/similar-region")
def similar_region(image_id: ImageId, selection: Region, response: Response, limit: int = Query(6, ge=1, le=12)):
    response.headers["Cache-Control"] = "no-store"
    with database() as db:
        row = db.execute(IMAGE_SELECT + " WHERE i.id = ?", (current_user_id(), image_id)).fetchone()
        if row is None:
            raise HTTPException(404, "Image not found.")
        reference = image_data(row)
        stored = db.execute("SELECT image_bytes FROM community_artworks WHERE image_id = ?", (image_id,)).fetchone()
        candidates = db.execute(f"""
            SELECT {IMAGE_COLUMNS}, e.vector, e.image_fingerprint FROM images i
            JOIN image_embeddings e ON e.image_id = i.id
            WHERE {MODEL_FILTER} AND i.id <> ? ORDER BY i.position, i.id
        """, (current_user_id(), MODEL_NAME, MODEL_REVISION, image_id)).fetchall()

    content = stored["image_bytes"] if stored else local_artwork_bytes(reference["url"])
    crop = region_pixels(content, selection)
    if not candidates:
        return {"same_style": [], "other_styles": []}
    return rank_regions(reference, content, candidates, encode_region(crop), image_data, limit)
