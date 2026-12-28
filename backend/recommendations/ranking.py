from collections import Counter
from dataclasses import dataclass

import numpy as np

from .discovery import mix_gallery
from .events import Event
from .settings import DAY, DEFAULTS

ACTION_LABELS = {
    "save": "saved",
    "like": "liked",
    "detail_view": "viewed",
    "similar_click": "opened from similar images",
    "tutorial_click": "opened a tutorial for",
}


@dataclass(frozen=True)
class Preference:
    vector: np.ndarray
    strength: float
    evidence: tuple[tuple[Event, float], ...]


def active_signals(events, weights):
    """Keep only the latest occurrence of each kind per image."""
    latest = {}
    for event in sorted(events, key=lambda event: event.occurred_at):
        key = (event.image_id, event.kind)
        if event.kind == "unlike":
            latest.pop((event.image_id, "like"), None)
        elif event.kind in weights:
            latest[key] = event
    return latest.values()


def build_preference(events, embeddings, now, settings=DEFAULTS):
    start = now - settings.history_days * DAY
    signals = active_signals((event for event in events if start <= event.occurred_at <= now), settings.weights)
    evidence = tuple(
        (event, settings.weights[event.kind] * 2 ** ((event.occurred_at - now) / (settings.half_life_days * DAY)))
        for event in signals if event.image_id in embeddings and settings.weights[event.kind] > 0
    )
    if not evidence:
        return None
    weighted = np.sum([embeddings[event.image_id] * weight for event, weight in evidence], axis=0)
    length = np.linalg.norm(weighted)
    if length <= 1e-8:
        return None
    return Preference(weighted / length, sum(weight for _, weight in evidence), evidence)


def why(image, interest, preference, embeddings, catalog, settings):
    vector = embeddings.get(image["id"])
    if preference is not None and vector is not None:
        matches = []
        for event, weight in preference.evidence:
            source = catalog.get(event.image_id)
            if source is None or event.image_id == image["id"]:
                continue
            similarity = float(vector @ embeddings[event.image_id])
            if similarity >= settings.explanation_similarity:
                matches.append((similarity * weight, event, source))
        if matches:
            _, event, source = max(matches, key=lambda match: match[0])
            return f'Visually similar to “{source["title"]}”, which you {ACTION_LABELS[event.kind]}.'
    if interest:
        return f'Matches your interest in {image["category"]}.'
    return "Included to give you more of the gallery to explore."


def subject_affinity(events, catalog, now, settings):
    affinity = Counter()
    total = 0.0
    start = now - settings.history_days * DAY
    for event in active_signals((event for event in events if start <= event.occurred_at <= now), settings.weights):
        subjects = catalog.get(event.image_id, {}).get("subjects", ())
        if not subjects:
            continue
        weight = settings.weights[event.kind] * 2 ** ((event.occurred_at - now) / (settings.half_life_days * DAY))
        total += weight
        for subject in subjects:
            affinity[subject] += weight
    return {subject: weight / max(settings.full_signal_weight, total) for subject, weight in affinity.items()}


def rank_images(images, embeddings, events, interests, now, limit, *,
                category="", settings=DEFAULTS, learned_scores=None, learned_source=None,
                styles=(), candidate_ids=None, browse=False, depth_mix=False):
    learned_scores = learned_scores or {}
    catalog = {image["id"]: image for image in images}
    preference = build_preference(events, embeddings, now, settings)
    share = settings.behavior_share * min(1.0, preference.strength / settings.full_signal_weight) if preference else 0
    seen_since = now - settings.seen_days * DAY
    seen = {event.image_id for event in events if seen_since <= event.occurred_at <= now}
    candidates = [image for image in images if not category or image["category"] == category]
    if candidate_ids is not None:
        candidates = [image for image in candidates if image["id"] in candidate_ids]
    affinity = subject_affinity(events, catalog, now, settings)
    scores = {}
    style_matches = {}
    for image in candidates:
        image_id = image["id"]
        interest = image["category"] in interests
        similarity = max(0.0, float(embeddings[image_id] @ preference.vector)) if preference and image_id in embeddings else 0
        scores[image_id] = (1 - share) * interest * (0.25 if styles else 1) + share * similarity
        style_matches[image_id] = next((style for style in image.get("styles", ()) if style in styles), None)
        subject_score = max((affinity.get(subject, 0) for subject in image.get("subjects", ())), default=0)
        metadata_score = 0.55 * bool(style_matches[image_id]) + 0.48 * subject_score
        scores[image_id] += metadata_score
        if image_id in learned_scores:
            scores[image_id] = (1 + learned_scores[image_id]) / 2 + 0.35 * metadata_score

    if browse:
        ordered = sorted(candidates, key=lambda image: -(scores[image["id"]] - 0.05 * (image["id"] in seen)))
        if depth_mix:
            return mix_gallery(ordered, embeddings, seen, affinity, settings.gallery_personalized_per_ten)[:limit]
        return ordered[:limit]

    # A recently seen image can fill an open slot in a small gallery or category.
    fresh = [image for image in candidates if image["id"] not in seen]
    repeated = [image for image in candidates if image["id"] in seen]
    results = []
    categories = Counter()
    selected_vectors = []
    pools = (fresh, repeated)
    if learned_scores:
        pools = tuple([image for image in pool if (image["id"] in learned_scores) == learned]
                      for pool in pools for learned in (True, False))
    for pool in pools:
        while pool and len(results) < limit:
            best_index = 0
            best_score = -float("inf")
            for index, image in enumerate(pool):
                vector = embeddings.get(image["id"])
                duplicate_cost = 0.0
                if vector is not None and selected_vectors:
                    closest = max(float(vector @ other) for other in selected_vectors)
                    duplicate_cost = settings.duplicate_penalty * max(0.0, closest - settings.duplicate_similarity) / (1 - settings.duplicate_similarity)
                category_cost = settings.category_penalty * min(categories[image["category"]], 3)
                adjusted = scores[image["id"]] - category_cost - duplicate_cost
                if adjusted > best_score:
                    best_score = adjusted
                    best_index = index
            image = pool.pop(best_index)
            categories[image["category"]] += 1
            if image["id"] in embeddings:
                selected_vectors.append(embeddings[image["id"]])
            learned = image["id"] in learned_scores
            reason = (
                "The two-tower model ranked this artwork using your interests and recent activity."
                if learned else why(image, image["category"] in interests, preference, embeddings, catalog, settings)
            )
            if not learned and style_matches[image["id"]]:
                reason = f"Matches your interest in {style_matches[image['id']]}."
            results.append({
                **image,
                "recommendation_score": round(scores[image["id"]], 6),
                "recommendation_reason": reason,
                "recommendation_mode": "learned" if learned else "adaptive",
                "recommendation_training_source": learned_source if learned else None,
            })
    return results
