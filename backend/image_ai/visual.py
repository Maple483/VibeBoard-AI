from hashlib import sha256
from io import BytesIO
from math import ceil, floor
from pathlib import Path

import numpy as np
from fastapi import HTTPException
from pydantic import BaseModel, Field, model_validator

from ..artwork.local_files import local_image_bytes
from ..artwork.metadata import DISCOVERY_STYLES
from ..routes.images import image_data
from .inference import inference_lock, local_encoder
from .vectors import cosine_scores, decode_vector

PUBLIC_DIR = Path(__file__).resolve().parents[2] / "frontend" / "public"
MAX_UPLOAD_BYTES = 8 * 1024 * 1024
MIN_EDGE = 16
MAX_EDGE = 4096
MAX_PIXELS = 16_000_000
UPLOAD_TYPES = {"image/jpeg": "JPEG", "image/png": "PNG", "image/webp": "WEBP"}
CLIP_UNAVAILABLE = "Visual search needs cached CLIP weights. Install the CLIP dependencies and run generate_embeddings."


class Region(BaseModel):
    x: float = Field(ge=0, lt=1)
    y: float = Field(ge=0, lt=1)
    width: float = Field(gt=0, le=1)
    height: float = Field(gt=0, le=1)

    @model_validator(mode="after")
    def within_image(self):
        if self.x + self.width > 1.00000001 or self.y + self.height > 1.00000001:
            raise ValueError("Select a region inside the artwork.")
        return self


def read_preview(url):
    try:
        return local_image_bytes(url, PUBLIC_DIR)
    except (OSError, ValueError) as exc:
        raise HTTPException(404, "The local artwork preview is unavailable.") from exc


def decode_reference(data, expected_format=None, region=None):
    try:
        from PIL import Image, ImageOps, UnidentifiedImageError
    except ImportError as exc:
        raise HTTPException(503, CLIP_UNAVAILABLE) from exc

    try:
        with Image.open(BytesIO(data), formats=list(UPLOAD_TYPES.values())) as source:
            if expected_format and source.format != expected_format:
                raise HTTPException(415, "The file contents do not match its image type.")
            if getattr(source, "is_animated", False):
                raise HTTPException(415, "Choose a still JPG, PNG, or WebP image.")
            if not (MIN_EDGE <= min(source.size) and max(source.size) <= MAX_EDGE
                    and source.width * source.height <= MAX_PIXELS):
                raise HTTPException(413, "Images must be 16 to 4096 pixels per side and at most 16 megapixels.")
            oriented = ImageOps.exif_transpose(source)
            if region:
                left, top = floor(region.x * oriented.width), floor(region.y * oriented.height)
                right = min(oriented.width, ceil((region.x + region.width) * oriented.width))
                bottom = min(oriented.height, ceil((region.y + region.height) * oriented.height))
                if min(right - left, bottom - top) < MIN_EDGE:
                    raise HTTPException(422, "Select a region at least 16 pixels wide and tall.")
                oriented = oriented.crop((left, top, right, bottom))
            if "A" in oriented.getbands() or "transparency" in oriented.info:
                rgba = oriented.convert("RGBA")
                matte = Image.new("RGBA", rgba.size, "white")
                return Image.alpha_composite(matte, rgba).convert("RGB")
            return oriented.convert("RGB")
    except Image.DecompressionBombError as exc:
        raise HTTPException(413, "The image dimensions are too large.") from exc
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        raise HTTPException(415, "Choose a valid JPG, PNG, or WebP image.") from exc


def suggest_style(encoder, vector):
    labels = list(DISCOVERY_STYLES)
    wording = {"Fashion": "fashion illustration", "Sketching": "pencil sketch", "Doodling": "hand drawn doodle"}
    text = encoder.encode_text([f"an artwork in the style of {wording.get(label, label)}" for label in labels])
    scores = cosine_scores(text, vector)
    best, runner_up = np.argsort(-scores, kind="stable")[:2]
    if scores[best] >= 0.26 and scores[best] - scores[runner_up] >= 0.025:
        return labels[best]
    return None


def visual_embedding(image, *, classify=False):
    try:
        with inference_lock:
            encoder = local_encoder()
            vector = encoder.encode_image(image)
            suggested = suggest_style(encoder, vector) if classify else None
        return vector, suggested
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        raise HTTPException(503, CLIP_UNAVAILABLE) from exc


def rank_visual(rows, vector, styles, *, exclude_id=None, reference_data=None, limit=12):
    # Prefer a same-style record if an exact copy also appears in another style.
    fingerprints = {row["image_fingerprint"] for row in rows if row["id"] == exclude_id}
    if reference_data is not None:
        fingerprints.add(sha256(reference_data).hexdigest())
    groups = {True: [], False: []}
    if rows:
        scores = cosine_scores(np.stack([decode_vector(row["vector"]) for row in rows]), vector)
        for index in np.argsort(-scores, kind="stable"):
            row = rows[index]
            if row["id"] == exclude_id or row["image_fingerprint"] in fingerprints:
                continue
            image = image_data(row)
            del image["vector"], image["image_fingerprint"]
            same = bool(set(styles).intersection(image["styles"]))
            groups[same].append((row["image_fingerprint"], {**image, "similarity": float(scores[index])}))

    def unique(group):
        selected = []
        for fingerprint, image in group:
            if fingerprint and fingerprint in fingerprints:
                continue
            fingerprints.add(fingerprint)
            selected.append(image)
            if len(selected) == limit:
                break
        return selected

    return {"reference_styles": list(styles), "catalog_ready": bool(rows),
            "same_style": unique(groups[True]), "other_styles": unique(groups[False])}
