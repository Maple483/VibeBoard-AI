from fastapi import APIRouter, HTTPException, Query, Request, Response
from starlette.concurrency import run_in_threadpool

from ..artwork.metadata import ART_STYLES
from ..database import DEMO_USER, database
from ..image_ai.vectors import decode_vector
from ..image_ai.visual import MAX_UPLOAD_BYTES, UPLOAD_TYPES, Region, decode_reference, rank_visual, read_preview, visual_embedding
from .image_ai import ImageId, embedding_rows
from .images import IMAGE_SELECT, image_data

router = APIRouter(prefix="/visual-search")


def catalog_reference(image_id, region=None):
    with database() as db:
        reference = db.execute(IMAGE_SELECT + " WHERE i.id = ?", (DEMO_USER, image_id)).fetchone()
        if reference is None:
            raise HTTPException(404, "Image not found.")
        rows = embedding_rows(db)
    styles = image_data(reference)["styles"]
    crop = decode_reference(read_preview(reference["url"]), region=region) if region else None
    if not rows:
        return rank_visual(rows, None, styles)
    stored = next((row for row in rows if row["id"] == image_id), None)
    if stored is not None and region is None:
        vector = decode_vector(stored["vector"])
    else:
        vector, _ = visual_embedding(crop if crop is not None else decode_reference(read_preview(reference["url"])))
    return rank_visual(rows, vector, styles, exclude_id=image_id)


@router.get("/images/{image_id}")
def artwork(image_id: ImageId, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return catalog_reference(image_id)


@router.post("/images/{image_id}/region")
def region_search(image_id: ImageId, region: Region, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return catalog_reference(image_id, region)


def uploaded_results(data, expected, style):
    image = decode_reference(data, expected_format=expected)
    with database() as db:
        rows = embedding_rows(db)
    vector, suggested = visual_embedding(image, classify=style == "auto") if rows else (None, None)
    chosen = suggested if style == "auto" else style
    return {
        **rank_visual(rows, vector, [chosen] if chosen else [], reference_data=data),
        "suggested_style": suggested,
    }


@router.post("/upload")
async def upload(request: Request, response: Response, style: str = Query("auto", max_length=80)):
    response.headers["Cache-Control"] = "no-store"
    if style not in ("", "auto") and style not in ART_STYLES:
        raise HTTPException(422, "Choose a supported art style.")
    mime = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    expected = UPLOAD_TYPES.get(mime)
    if expected is None:
        raise HTTPException(415, "Choose a JPG, PNG, or WebP image.")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "Choose an image no larger than 8 MiB.")
        data.extend(chunk)
    return await run_in_threadpool(uploaded_results, data, expected, style)
