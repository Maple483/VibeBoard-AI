"""Retrieve document text without comparing it to CLIP image vectors."""
import json
import logging

import numpy as np

from .embeddings import SEMANTIC, lexical_vector, sentence_encoder, terms
from .ingest import ingest

log = logging.getLogger(__name__)


def query_vector(db, query):
    indexed = db.execute("SELECT 1 FROM coach_chunks WHERE semantic_model = ? LIMIT 1", (SEMANTIC,)).fetchone()
    if indexed is None:
        return None
    try:
        return sentence_encoder().encode(query, normalize_embeddings=True)
    except (ImportError, OSError, ValueError, RuntimeError):
        log.debug("The coach's optional text model is unavailable", exc_info=True)
        return None


def rank(db, query, *, styles=(), medium="", visual_terms=(), limit=3):
    query_terms = terms(query)
    if not query_terms:
        return []
    ingest(db)
    lexical = lexical_vector(query)
    semantic = query_vector(db, query)
    medium_terms = terms(medium) | ({"graphite"} if "pencil" in terms(medium) else set())
    region_terms = terms(" ".join(visual_terms))
    results = []
    for row in db.execute("SELECT * FROM coach_chunks"):
        source = json.loads(row["source"])
        if styles and source["style"] not in (*styles, "All"):
            continue
        focus = terms(source["title"] + " " + source["terms"])
        focus_hits = query_terms & focus
        passage_hits = query_terms & terms(source["text"])
        text_score = 0.0
        if semantic is not None and row["semantic_model"] == SEMANTIC and row["semantic"]:
            text_score = float(np.frombuffer(row["semantic"], dtype="<f4") @ semantic)
        if not focus_hits and text_score < .53:
            continue
        cosine = float(np.frombuffer(row["lexical"], dtype="<f4") @ lexical)
        score = 2 * len(focus_hits) + .45 * len(passage_hits) + .55 * cosine + 2 * max(text_score, 0)
        score += .55 * bool(medium_terms & terms(source["medium"]))
        score += .35 * bool(region_terms & focus)
        score += .25 * ("Materials:" in source["text"])
        results.append((score, source))
    results.sort(key=lambda item: (-item[0], item[1]["id"]))
    unique = {}
    for score, source in results:
        unique.setdefault(source["document_id"], {**source, "score": round(score, 3)})
    return list(unique.values())[:limit]
