from time import time
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response
from pydantic import BaseModel, Field

from ..database import database
from ..identity import current_user_id
from ..recommendations.catalog import read_embeddings
from ..recommendations.events import read_history, record_event
from ..recommendations.ranking import rank_images
from ..recommendations.settings import DAY, DEFAULTS
from ..recommendations.training_consent import training_scope
from .images import IMAGE_SELECT, image_data, require_image, selected_styles

router = APIRouter()


class Interaction(BaseModel):
    image_id: int = Field(ge=1, le=2**63 - 1)
    kind: Literal["impression", "detail_view", "similar_click", "tutorial_click"]
    event_id: UUID


@router.post("/interactions")
def interaction(event: Interaction):
    with database() as db:
        require_image(db, event.image_id)
        recorded = record_event(db, current_user_id(), event.image_id, event.kind, str(event.event_id))
    return {"recorded": recorded}


@router.get("/recommendations")
def recommendations(request: Request, response: Response, limit: int = Query(20, ge=1, le=100),
                    category: str = Query("", max_length=120)):
    response.headers["Cache-Control"] = "no-store"
    now = time()
    with database() as db:
        db.execute("BEGIN")
        images = [image_data(row) for row in db.execute(IMAGE_SELECT + " ORDER BY i.position, i.id", (current_user_id(),))]
        interests = {row["category"] for row in db.execute(
            "SELECT category FROM interests WHERE user_id = ?", (current_user_id(),)
        )}
        styles = selected_styles(db)
        embeddings = read_embeddings(db)
        pending = {row["image_id"] for row in db.execute("SELECT image_id FROM community_artworks")
                   if row["image_id"] not in embeddings}
        images = [image for image in images if image["id"] not in pending]
        scope = training_scope(db)
        history = read_history(db, current_user_id(), now - max(DEFAULTS.history_days, DEFAULTS.seen_days) * DAY, now)

    scores, source = request.app.state.learned_recommender.score(
        images, embeddings, history, interests, now, category=category, scope=scope
    )
    return rank_images(images, embeddings, history, interests, now, limit, category=category,
                       learned_scores=scores, learned_source=source, styles=styles)
