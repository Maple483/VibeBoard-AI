from hashlib import sha256
from io import BytesIO
from math import ceil, floor
from pathlib import Path

import numpy as np
from fastapi import HTTPException
from PIL import Image, ImageOps
from pydantic import BaseModel, Field, model_validator

from ..artwork.local_files import local_image_bytes
from ..image_ai.inference import inference_lock, local_encoder
from ..image_ai.vectors import cosine_scores, decode_vector

PUBLIC_DIR = Path(__file__).resolve().parents[2] / "frontend" / "public"
MIN_REGION_PIXELS = 16
MIN_SIMILARITY = 0.22


class Region(BaseModel):
    left: float = Field(ge=0, lt=1)
    top: float = Field(ge=0, lt=1)
    right: float = Field(gt=0, le=1)
    bottom: float = Field(gt=0, le=1)

    @model_validator(mode="after")
    def validate_order(self):
        if self.right <= self.left or self.bottom <= self.top:
            raise ValueError("Select a rectangle with a positive width and height.")
        return self


def region_pixels(content, region):
    try:
        with Image.open(BytesIO(content)) as source:
            image = ImageOps.exif_transpose(source)
            w, h = image.size
            left, top = floor(region.left * w), floor(region.top * h)
            right, bottom = ceil(region.right * w), ceil(region.bottom * h)
            if min(right - left, bottom - top) < MIN_REGION_PIXELS:
                raise HTTPException(422, "Select a region at least 16 pixels wide and tall.")
            return image.crop((left, top, right, bottom)).convert("RGB")
    except (Image.DecompressionBombError, OSError, ValueError) as error:
        raise HTTPException(422, "The artwork could not be opened for a region search.") from error


def local_artwork_bytes(url):
    try:
        return local_image_bytes(url, PUBLIC_DIR)
    except (OSError, ValueError) as error:
        raise HTTPException(404, "The stored artwork image is unavailable.") from error


def artwork_bytes(db, artwork):
    stored = db.execute("SELECT image_bytes FROM community_artworks WHERE image_id = ?", (artwork["id"],)).fetchone()
    return stored["image_bytes"] if stored else local_artwork_bytes(artwork["url"])


def encode_region(image):
    try:
        # The same lazy cached encoder is used by subject search and upload autofill.
        with inference_lock:
            return local_encoder().encode_image(image)
    except (ImportError, OSError, RuntimeError, ValueError) as error:
        raise HTTPException(503, "Region search needs cached CLIP weights. Set up CLIP and try again.") from error


def rank_regions(reference, content, candidates, vector, serialize, limit):
    groups = {True: [], False: []}
    fingerprint = sha256(content).hexdigest()
    if candidates:
        vectors = np.stack([decode_vector(candidate["vector"]) for candidate in candidates])
        scores = cosine_scores(vectors, vector)
        reference_styles = set(reference["styles"])
        for index in np.argsort(-scores, kind="stable"):
            candidate = candidates[index]
            if candidate["image_fingerprint"] == fingerprint or scores[index] < MIN_SIMILARITY:
                continue
            image = serialize(candidate)
            del image["vector"], image["image_fingerprint"]
            groups[bool(reference_styles.intersection(image["styles"]))].append(
                (candidate["image_fingerprint"], {**image, "similarity": float(scores[index])})
            )

    seen_urls = {reference[field] for field in ("url", "original_url") if reference[field]}
    seen_hashes = {fingerprint}

    def take(group):
        result = []
        for digest, item in group:
            urls = {item[field] for field in ("url", "original_url") if item[field]}
            if digest in seen_hashes or urls & seen_urls:
                continue
            seen_hashes.add(digest)
            seen_urls.update(urls)
            result.append(item)
            if len(result) == limit:
                break
        return result

    return {"same_style": take(groups[True]), "other_styles": take(groups[False])}
