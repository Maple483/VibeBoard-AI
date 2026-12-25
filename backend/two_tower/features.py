import json
from collections import Counter
from hashlib import sha256
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ..image_ai.settings import EMBEDDING_DIM
from ..recommendations.ranking import active_signals, build_preference
from ..recommendations.settings import DAY, DEFAULTS

FEATURE_VERSION = 1
DEFAULT_CHECKPOINT = Path(__file__).resolve().parents[2] / "models" / "vibeboard-two-tower.pt"
POSITIVES = {"like": 1, "save": 1}
MIN_POSITIVE_IMAGES = 2


@dataclass(frozen=True)
class FeatureSpec:
    categories: tuple[str, ...]
    media: tuple[str, ...]

    @classmethod
    def from_catalog(cls, images):
        return cls(tuple(sorted({image["category"] for image in images})),
                   tuple(sorted({image["medium"] for image in images})))

    @property
    def user_dim(self):
        return 3 * EMBEDDING_DIM + len(self.categories) + 3

    @property
    def image_dim(self):
        return EMBEDDING_DIM + len(self.categories) + len(self.media)


def catalog_signature(images, embeddings):
    digest = sha256()
    for image in sorted(images, key=lambda item: item["id"]):
        vector = embeddings.get(image["id"])
        if vector is not None:
            digest.update(json.dumps([image["id"], image["category"], image["medium"]]).encode("utf-8"))
            digest.update(vector.tobytes())
    return digest.hexdigest()


def image_features(image, vector, spec):
    return np.concatenate((
        vector,
        np.array([category == image["category"] for category in spec.categories], dtype=np.float32),
        np.array([medium == image["medium"] for medium in spec.media], dtype=np.float32),
    )).astype(np.float32, copy=False)


def prior_interests(history, images_by_id):
    counts = Counter(
        images_by_id[event.image_id]["category"] for event in active_signals(history, POSITIVES)
        if event.image_id in images_by_id
    )
    return {category for category, _ in counts.most_common(2)}


def user_features(history, embeddings, interests, now, spec):
    start = now - DEFAULTS.history_days * DAY
    recent = [event for event in history if start <= event.occurred_at <= now]
    positives = [event for event in active_signals(recent, POSITIVES) if event.image_id in embeddings]
    if len({event.image_id for event in positives}) < MIN_POSITIVE_IMAGES:
        return None

    summaries = []
    for kind in POSITIVES:
        vectors = [embeddings[event.image_id] for event in positives if event.kind == kind]
        summaries.append(np.mean(vectors, axis=0) if vectors else np.zeros(EMBEDDING_DIM, dtype=np.float32))
    preference = build_preference(recent, embeddings, now)
    summaries.append(preference.vector if preference else np.zeros(EMBEDDING_DIM, dtype=np.float32))
    counts = [sum(event.kind == kind for event in positives) for kind in POSITIVES]
    counts.append(len(preference.evidence) if preference else 0)
    return np.concatenate((
        *summaries,
        np.array([category in interests for category in spec.categories], dtype=np.float32),
        np.minimum(np.log1p(counts) / 4, 1).astype(np.float32),
    )).astype(np.float32, copy=False)
