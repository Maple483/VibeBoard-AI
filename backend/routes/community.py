from base64 import b64decode
from binascii import Error
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from ..artwork.community import MAX_PUBLISH_BYTES, Publication, publish_artwork
from ..database import DEMO_USER, database
from ..artwork.uploads import MAX_IMAGE_BYTES, read_artwork, read_limited, suggest_metadata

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
    return await run_in_threadpool(publish_artwork, DEMO_USER, publication, artwork)


@router.get("/media/{key}.jpg")
def media(key: UUID):
    with database() as db:
        row = db.execute("SELECT image_bytes FROM community_artworks WHERE storage_key = ?", (key.hex,)).fetchone()
    if row is None:
        raise HTTPException(404, "Artwork image not found.")
    return Response(row["image_bytes"], media_type="image/jpeg",
                    headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})
