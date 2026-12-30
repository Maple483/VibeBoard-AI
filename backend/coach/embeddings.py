"""Text embeddings for coach documents only."""
from collections import Counter
from functools import lru_cache
from hashlib import blake2s
import re

import numpy as np

LEXICAL = "vibeboard-terms-v2"
SEMANTIC_NAME = "sentence-transformers/all-MiniLM-L6-v2"
SEMANTIC_REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
SEMANTIC = f"{SEMANTIC_NAME}@{SEMANTIC_REVISION}"
LEXICAL_DIM = 1024

STOP = set("""a an at and am are as be by can could did do does for from had has have here
how i in is it make me my of on or should so tell that the their these they this those to use
used using was were what when where which who why will with would you your artwork art draw
drawing recreate achieve need want try show please recommend technique materials steps""".split())
ALIASES = {
    "colours": "colour", "colors": "colour", "color": "colour", "shades": "shade",
    "grades": "grade", "pencils": "pencil", "lines": "line", "shadows": "shadow",
    "points": "point", "buildings": "building", "rooms": "room", "outlines": "outline",
    "blending": "blend", "blended": "blend", "crosshatching": "hatching",
    "hatch": "hatching", "hatches": "hatching", "strokes": "stroke",
    "elevations": "elevation", "plans": "plan", "values": "value",
}


def terms(text):
    return {ALIASES.get(word, word) for word in re.findall(r"[a-z0-9]+", text.lower()) if word not in STOP}


def lexical_vector(text):
    vector = np.zeros(LEXICAL_DIM, dtype="<f4")
    counts = Counter(ALIASES.get(word, word) for word in re.findall(r"[a-z0-9]+", text.lower()) if word not in STOP)
    for word, count in counts.items():
        digest = int.from_bytes(blake2s(word.encode(), digest_size=4).digest(), "little")
        vector[digest % LEXICAL_DIM] += (1 if digest & LEXICAL_DIM else -1) * (1 + np.log(count))
    length = np.linalg.norm(vector)
    return vector / length if length else vector


@lru_cache(maxsize=2)
def sentence_encoder(local_only=True):
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(SEMANTIC_NAME, revision=SEMANTIC_REVISION, device="cpu", local_files_only=local_only)
