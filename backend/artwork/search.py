import logging
from functools import lru_cache
from threading import Lock

from .metadata import SUBJECTS, concepts, words

logger = logging.getLogger(__name__)
_encoder_lock = Lock()


@lru_cache(maxsize=1)
def text_encoder():
    try:
        from ..image_ai.clip_encoder import CLIPEncoder

        return CLIPEncoder(local_files_only=True, include_tags=False)
    except (ImportError, OSError, RuntimeError, ValueError):
        logger.debug("Cached CLIP text encoder unavailable. Using metadata search.")
        return None


def singular(word):
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def metadata_match(image, query):
    fields = [image[key] for key in ("title", "artist", "category", "medium")]
    fields.extend(image["styles"] + image["subjects"] + image["tags"])
    subject_terms = set(image["subjects"])
    fields.extend(alias for subject, aliases in SUBJECTS.items() if subject in subject_terms for alias in aliases)
    normalized = [" ".join(words(field)) for field in fields]
    if any(query in field for field in normalized):
        return True
    available = {singular(word) for field in normalized for word in field.split()}
    return all(singular(word) in available for word in query.split())


def semantic_results(query, images, embeddings):
    # Use semantic retrieval only for recognizable subject phrases after metadata
    # yields no hits. Style membership is already enforced by the caller.
    candidates = [image for image in images if image["id"] in embeddings]
    if not candidates:
        return []
    with _encoder_lock:
        encoder = text_encoder()
        if encoder is None:
            return []
        try:
            vector = encoder.encode_text([f"artwork depicting {query}"])[0]
        except (OSError, RuntimeError, ValueError):
            logger.debug("CLIP text encoding failed. Using metadata search.")
            return []
    matches = [(float(embeddings[image["id"]] @ vector), image) for image in candidates]
    matches.sort(key=lambda result: -result[0])
    threshold = 0.28 if concepts(query, SUBJECTS) else 0.31
    return [image for score, image in matches[:8] if score >= threshold]
