from fastapi import APIRouter, Request, Response

from ..database import database
from ..tutorials.curated import CURATED
from ..tutorials.matching import describe_artwork, filter_live, rank_curated
from ..tutorials.youtube import YouTubeUnavailable
from .image_ai import ImageId, read_image_detail

router = APIRouter(prefix="/images")


@router.get("/{image_id}/tutorials")
def tutorials(image_id: ImageId, request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    with database() as db:
        image = read_image_detail(db, image_id)
    artwork = describe_artwork(image, [item["tag"] for item in image["ai_tags"]])
    return tutorial_matches(artwork, request.app.state.youtube_search)


def tutorial_matches(artwork, youtube, *, extra_terms=(), allowed_video=None):
    terms = (*artwork.search_terms(), *extra_terms)
    curated = CURATED if allowed_video is None else [video for video in CURATED if allowed_video(video)]
    status = "available" if youtube.configured else "disabled"
    source = "curated"
    matches = []
    videos = ()
    match_type = "exact"
    if terms and youtube.configured:
        try:
            # The cache key is the full query, including subject, medium and style.
            videos = youtube.search(" ".join((*terms, "art tutorial")))
            if allowed_video is not None:
                videos = [video for video in videos if allowed_video(video)]
            matches = filter_live(artwork, videos)
            if matches:
                source = "youtube"
        except YouTubeUnavailable:
            status = "unavailable"
    if not matches:
        matches = rank_curated(artwork, curated)
    if not matches:
        match_type = "related_technique"
        matches = filter_live(artwork, videos, related=True)
        if matches:
            source = "youtube"
        else:
            matches = rank_curated(artwork, curated, related=True)
    return {
        "youtube_status": status,
        "source": source if matches else None,
        "tutorials": [
            {
                "id": video.video_id,
                "title": video.title,
                "channel": video.channel,
                "thumbnail_url": video.thumbnail_url,
                "url": f"https://www.youtube.com/watch?v={video.video_id}",
                "link_type": "video",
                "match_explanation": explanation,
                "match_type": match_type,
            } for video, explanation in matches
        ],
    }
