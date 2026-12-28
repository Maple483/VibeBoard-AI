from fastapi import APIRouter, Request
from starlette.concurrency import run_in_threadpool

from ..artwork.uploads import MAX_IMAGE_BYTES, read_artwork, read_limited, suggest_metadata

router = APIRouter(prefix="/community")


def suggest(data, mime):
    return suggest_metadata(read_artwork(data, mime))


@router.post("/suggestions")
async def suggestions(request: Request):
    mime = request.headers.get("content-type", "").partition(";")[0].strip().lower()
    return await run_in_threadpool(suggest, await read_limited(request, MAX_IMAGE_BYTES), mime)
