from base64 import b64decode
from binascii import Error
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, StrictBool, ValidationError
from starlette.concurrency import run_in_threadpool

from ..artwork.community import (
    MAX_PUBLISH_BYTES, ArtworkMetadata, Publication, delete_artwork, owned_artwork, publish_artwork, update_artwork,
)
from ..artwork.uploads import MAX_IMAGE_BYTES, read_artwork, read_limited, suggest_metadata
from ..database import database
from ..identity import current_user_id
from .image_ai import ImageId

router = APIRouter(prefix="/community")


def suggest(data, mime):
    return suggest_metadata(read_artwork(data, mime))


@router.post("/suggestions")
async def suggestions(request: Request):
    mime = request.headers.get("content-type", "").partition(";")[0].strip().lower()
    return await run_in_threadpool(suggest, await read_limited(request, MAX_IMAGE_BYTES), mime)


@router.post("", status_code=201)
async def publish(request: Request):
    if request.headers.get("content-type", "").partition(";")[0].strip().lower() != "application/json":
        raise HTTPException(415, "Publish artwork using the upload form.")
    data = await read_limited(request, MAX_PUBLISH_BYTES)
    try:
        publication = Publication.model_validate_json(data)
        artwork = b64decode(publication.image_base64, validate=True)
    except ValidationError as error:
        raise HTTPException(422, error.errors(include_input=False)[0]["msg"]) from error
    except (Error, ValueError) as error:
        raise HTTPException(422, "The artwork data is invalid.") from error
    return await run_in_threadpool(publish_artwork, current_user_id(), publication, artwork)


@router.get("/media/{key}.jpg")
def media(key: UUID):
    with database() as db:
        row = db.execute("SELECT image_bytes FROM community_artworks WHERE storage_key = ?", (key.hex,)).fetchone()
    if row is None:
        raise HTTPException(404, "Artwork image not found.")
    return Response(row["image_bytes"], media_type="image/jpeg",
                    headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})


class InteractionConsent(BaseModel):
    allowed: StrictBool


@router.get("/mine")
def mine(response: Response):
    response.headers["Cache-Control"] = "no-store"
    with database() as db:
        allowed = db.execute("SELECT 1 FROM training_interaction_consents WHERE user_id=?", (current_user_id(),)).fetchone()
        return {"artworks": owned_artwork(db, current_user_id()), "interaction_training": bool(allowed)}


@router.put("/interaction-training")
def interaction_consent(consent: InteractionConsent):
    with database() as db:
        if consent.allowed:
            db.execute("INSERT OR IGNORE INTO training_interaction_consents VALUES (?, ?)",
                       (current_user_id(), datetime.now(timezone.utc).isoformat()))
        else:
            db.execute("DELETE FROM training_interaction_consents WHERE user_id=?", (current_user_id(),))
    return {"allowed": consent.allowed}


@router.patch("/{image_id}")
def edit(image_id: ImageId, metadata: ArtworkMetadata):
    update_artwork(current_user_id(), image_id, metadata)
    return {"updated": True}


@router.delete("/{image_id}", status_code=204)
def remove(image_id: ImageId):
    delete_artwork(current_user_id(), image_id)
