"""Pixel measurements and optional CLIP hints for an artwork crop."""
from functools import lru_cache
import os

import numpy as np
from PIL import Image

from ..image_ai.inference import inference_lock, local_encoder

HINTS = (
    ("portrait", "a black and white drawing of a person's portrait"),
    ("building", "an architectural drawing of the exterior of a building"),
    ("interior", "a drawing of the inside of a room or hallway in perspective"),
    ("landscape", "a drawing of a natural landscape and trees"),
    ("hatching", "a close up of parallel ink hatching marks and crossed strokes"),
    ("blending", "a close up of a smooth shaded graphite gradient"),
    ("contour", "a close up of a clear ink contour with varying line weights"),
)


def palette(image, count=5):
    # Nearest-neighbour sampling preserves actual source pixel values.
    sampled = image.copy()
    sampled.thumbnail((128, 128), Image.Resampling.NEAREST)
    pixels = np.asarray(sampled).reshape(-1, 3)
    indexed = sampled.quantize(colors=count, method=Image.Quantize.MEDIANCUT)
    labels = np.asarray(indexed).ravel()
    swatches = []
    for label in np.argsort(-np.bincount(labels)):
        group = pixels[labels == label].astype(np.float32)
        if not group.size:
            continue
        distances = np.sum((group - group.mean(axis=0)) ** 2, axis=1)
        rgb = group[np.argmin(distances)].astype(int).tolist()
        swatches.append({"hex": "#{:02X}{:02X}{:02X}".format(*rgb), "rgb": rgb,
                         "percentage": round(100 * len(group) / len(pixels), 1)})
    return swatches


@lru_cache(maxsize=1)
def clip_labels():
    return local_encoder().encode_text([description for _, description in HINTS])


def region_hints(image):
    if os.environ.get("VIBEBOARD_COACH_CLIP", "").lower() not in ("1", "true"):
        return []
    try:
        with inference_lock:
            vector = local_encoder().encode_image(image)
            scores = clip_labels() @ vector
    except (ImportError, OSError, RuntimeError, ValueError):
        return []
    ordered = np.argsort(-scores)
    top = ordered[0]
    return [HINTS[top][0]] if scores[top] >= .22 and scores[top] - scores[ordered[1]] >= .015 else []


def analyze(image):
    return {"width": image.width, "height": image.height, "palette": palette(image), "hints": region_hints(image)}
