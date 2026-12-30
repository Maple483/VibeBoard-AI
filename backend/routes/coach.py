from dataclasses import replace
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field, StringConstraints

from ..artwork.metadata import SUBJECTS, combine, concepts
from ..coach.answering import offline_answer, palette_question, retrieval_question
from ..coach.generation import generate
from ..coach.ingest import STYLES
from ..coach.retrieval import rank
from ..coach.visual import analyze, region_hints
from ..database import database
from ..image_ai.regions import Region, artwork_bytes, region_pixels
from ..tutorials.matching import TECHNIQUES, describe_artwork
from .image_ai import ImageId, read_image_detail
from .tutorials import tutorial_matches

router = APIRouter()
Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=450)]
MATERIAL_NOTE = "Pixel colours alone cannot establish the original pigment, pencil grade, or drawing materials."
COACH_TECHNIQUES = {
    **TECHNIQUES,
    "hatching": ("hatching", "cross hatching", "crosshatching"),
    "line weight": ("line weight", "line weights", "contour", "outline"),
    "orthographic projection": ("orthographic", "elevation", "floor plan"),
}


class CoachRequest(BaseModel):
    region: Region
    question: Question
    history: list[Question] = Field(default_factory=list, max_length=4)


def read_crop(image_id, region):
    with database() as db:
        artwork = read_image_detail(db, image_id)
        if not any(style in STYLES for style in artwork["styles"]):
            raise HTTPException(422, "The Art Coach covers Sketching, Line Art and Architectural Drawing.")
        content = artwork_bytes(db, artwork)
    return artwork, region_pixels(content, region)


@router.post("/images/{image_id}/coach/region")
def coach_region(image_id: ImageId, region: Region):
    _, crop = read_crop(image_id, region)
    return {**analyze(crop), "material_note": MATERIAL_NOTE}


@router.get("/coach/knowledge")
def coach_knowledge(q: Annotated[str, Query(min_length=1, max_length=450)], style: str = "", medium: str = ""):
    style = style.strip()
    if style and style not in STYLES:
        raise HTTPException(422, "Choose Sketching, Line Art or Architectural Drawing.")
    with database() as db:
        return {"sources": rank(db, q, styles=(style,) if style else (), medium=medium[:120])}


@router.post("/images/{image_id}/coach/questions")
def ask_coach(image_id: ImageId, body: CoachRequest):
    artwork, crop = read_crop(image_id, body.region)
    analysis = analyze(crop)
    query = retrieval_question(body.question, body.history)
    styles = tuple(style for style in artwork["styles"] if style in STYLES)
    measured = palette_question(query)
    with database() as db:
        sources = [] if measured else rank(db, query, styles=styles, medium=artwork["medium"], visual_terms=analysis["hints"])

    answer = None
    status = "measured" if measured else "insufficient"
    if sources:
        context = {
            "artwork": {key: artwork[key] for key in ("title", "styles", "medium", "subjects")},
            "crop": analysis, "question": body.question, "previous_questions": body.history,
            "evidence": [{"id": item["id"], "title": item["title"], "text": item["text"]} for item in sources],
        }
        answer, status = generate(crop, context, sources)
    if answer is None:
        answer = offline_answer(query, analysis, sources)

    citations = {item["id"]: item for item in sources}
    return {
        **answer, "generation_status": status, "analysis": analysis, "material_note": MATERIAL_NOTE,
        "citations": [citations[source_id] for source_id in answer["source_ids"]],
        "references": sources,
    }


@router.post("/images/{image_id}/coach/tutorials")
def coach_tutorials(image_id: ImageId, body: CoachRequest, request: Request):
    artwork, crop = read_crop(image_id, body.region)
    query = retrieval_question(body.question, body.history)
    techniques = concepts(query, COACH_TECHNIQUES)
    if not techniques or palette_question(query):
        return {"tutorials": [], "youtube_status": "disabled", "source": None}

    recorded_tags = [tag["tag"] for tag in artwork["ai_tags"]]
    traits = describe_artwork(artwork, recorded_tags)
    hints = region_hints(crop)
    crop_subjects = concepts(" ".join(hints), SUBJECTS)
    traits = replace(traits, techniques=combine(techniques, traits.techniques),
                     subjects=combine(crop_subjects, traits.subjects),
                     required_subjects=traits.required_subjects or crop_subjects)

    def relevant(video):
        described = concepts(f"{video.title} {video.description}", COACH_TECHNIQUES)
        return bool(set(described) & set(techniques))

    suffix = tuple(hint for hint in hints if hint not in traits.search_terms())
    return tutorial_matches(traits, request.app.state.youtube_search, extra_terms=suffix, allowed_video=relevant)
