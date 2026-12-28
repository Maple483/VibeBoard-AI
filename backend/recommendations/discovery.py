from collections import Counter

import numpy as np


def personal_slot(position, ratios):
    """Spread personalized slots across each ten-item block, starting with one."""
    depth, offset = divmod(position, 10)
    quota = ratios[min(depth, len(ratios) - 1)]
    return (offset * quota + 9) // 10 < ((offset + 1) * quota + 9) // 10


def mix_gallery(ordered, embeddings, seen, affinity, ratios):
    # Personal ranking comes from the existing adaptive or learned scorer.
    # Discovery combines a relevance prior with novelty and diversity.
    remaining = {image["id"]: image for image in ordered}
    relevance = {image_id: 1 - index / max(1, len(remaining) - 1)
                 for index, image_id in enumerate(remaining)}
    subjects = Counter()
    chosen = []
    closest = {}
    embedded_ids = [image_id for image_id in remaining if image_id in embeddings]
    matrix = np.stack([embeddings[image_id] for image_id in embedded_ids]) if embedded_ids else None


    def discovery_score(image):
        image_id = image["id"]
        labels = image.get("subjects", ())
        unfamiliar = min((affinity.get(label, 0) for label in labels), default=0)
        repetition = min((subjects[label] for label in labels), default=0)
        return (0.35 * (image_id not in seen) + 0.25 / (1 + repetition)
                + 0.25 * relevance[image_id] + 0.15 * (1 - unfamiliar)
                - 0.35 * closest.get(image_id, 0))

    while remaining:
        image = (next(iter(remaining.values())) if personal_slot(len(chosen), ratios)
                 else max(remaining.values(), key=discovery_score))
        image_id = image["id"]
        del remaining[image_id]
        chosen.append(image)
        subjects.update(image.get("subjects", ()))
        if image_id in embeddings:
            row = np.clip(np.einsum("ij,j->i", matrix, embeddings[image_id]), 0, 1)
            for candidate, similarity in zip(embedded_ids, row):
                closest[candidate] = max(closest.get(candidate, 0), float(similarity))
    return chosen
