import logging
from functools import lru_cache
from io import BytesIO

import numpy as np
from fastapi import HTTPException, Request
from PIL import Image, ImageOps

from ..image_ai.settings import TAG_COUNT, TAG_PROMPTS
from ..image_ai.inference import inference_lock, local_encoder
from ..image_ai.vectors import cosine_scores
from .metadata import ART_STYLES, SUBJECTS

logger = logging.getLogger(__name__)
MAX_IMAGE_BYTES = 8 * 1024 * 1024
IMAGE_TYPES = {"image/jpeg": "JPEG", "image/png": "PNG", "image/webp": "WEBP"}
MEDIA = ("graphite pencil", "ink", "watercolor", "oil pastel", "oil paint", "acrylic", "digital illustration")
STYLE_PROMPTS = {
    "Fashion": "fashion illustration",
    "Sketching": "loose hand drawn sketch",
    "Digital Art": "digital illustration",
    "Manga": "Japanese manga comic drawing",
}


async def read_limited(request: Request, limit: int):
    size = request.headers.get("content-length", "")
    if size.isascii() and size.isdecimal() and (len(size) > 10 or int(size) > limit):
        raise HTTPException(413, "The upload is too large. Choose an artwork up to 8 MiB.")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > limit:
            raise HTTPException(413, "The upload is too large. Choose an artwork up to 8 MiB.")
        data.extend(chunk)
    return data


def read_artwork(data, mime):
    expected_format = IMAGE_TYPES.get(mime)
    if not expected_format:
        raise HTTPException(415, "Choose a JPG, PNG or WebP image.")
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(413, "Choose an artwork up to 8 MiB.")
    try:
        with Image.open(BytesIO(data), formats=list(IMAGE_TYPES.values())) as source:
            if source.format != expected_format or getattr(source, "is_animated", False):
                raise HTTPException(415, "The file must be a still image that matches its declared type.")
            width, height = source.size
            if min(width, height) < 16 or max(width, height) > 4096 or width * height > 16_000_000:
                raise HTTPException(413, "Artwork must be 16 to 4096 pixels per side and at most 16 megapixels.")
            oriented = ImageOps.exif_transpose(source).convert("RGBA")
            matte = Image.new("RGBA", oriented.size, "white")
            rgb = Image.alpha_composite(matte, oriented).convert("RGB")
            return rgb
    except Image.DecompressionBombError as error:
        raise HTTPException(413, "The artwork dimensions are too large.") from error
    except (OSError, SyntaxError, ValueError) as error:
        raise HTTPException(415, "Choose a valid JPG, PNG or WebP image.") from error


@lru_cache(maxsize=4)
def prompt_vectors(encoder, prompts):
    return encoder.encode_text(prompts)


def confident(scores, labels, *, floor=0.24, margin=0.01):
    first, second = np.argsort(-scores, kind="stable")[:2]
    return labels[first] if scores[first] >= floor and scores[first] - scores[second] >= margin else ""


def suggest_metadata(image):
    styles = tuple(ART_STYLES)
    subjects = tuple(SUBJECTS)
    prompts = (
        tuple(f"an artwork in the style of {STYLE_PROMPTS.get(style, style)}" for style in styles)
        + tuple(f"an artwork depicting {subject}" for subject in subjects)
        + tuple(f"artwork made using {medium}" for medium in MEDIA)
    )
    try:
        with inference_lock:
            encoder = local_encoder()
            scores = cosine_scores(prompt_vectors(encoder, prompts), encoder.encode_image(image))
    except (ImportError, OSError, ValueError, RuntimeError) as error:
        logger.info("Upload autofill is unavailable (%s).", type(error).__name__)
        raise HTTPException(503, "AI autofill needs cached CLIP weights. You can fill in the metadata yourself.") from error
    style_scores, subject_scores, media_scores = np.split(scores, [len(styles), len(styles) + len(subjects)])
    style = confident(style_scores, styles)
    subject = confident(subject_scores, subjects, margin=0.008)
    medium = confident(media_scores, MEDIA, floor=0.29, margin=0.024)
    tags = [subjects[index] for index in np.argsort(-subject_scores, kind="stable")[:3]
            if subject_scores[index] >= 0.25]
    tags = list(dict.fromkeys([label for label in (style, subject, medium, *tags) if label]))
    title = f"{subject.capitalize()} ({style})" if subject and style else subject.capitalize() or style
    return {"style": style, "subject": subject, "medium": medium, "tags": tags, "title": title}

def encode_artwork(image):
    """Return a compatible vector and tags, or leave the artwork ready for a later backfill."""
    try:
        with inference_lock:
            encoder = local_encoder()
            vector = encoder.encode_image(image)
            prompts = tuple(prompt for _, prompt in TAG_PROMPTS)
            scores = cosine_scores(prompt_vectors(encoder, prompts), vector)
    except (ImportError, OSError, ValueError, RuntimeError) as error:
        logger.info("Community embedding left pending (%s).", type(error).__name__)
        return None
    tags = [(TAG_PROMPTS[index][0], float(scores[index]))
            for index in np.argsort(-scores, kind="stable")[:TAG_COUNT]]
    return vector, tags
