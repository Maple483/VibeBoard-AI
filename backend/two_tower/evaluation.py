import numpy as np

from ..recommendations.ranking import active_signals, rank_images
from ..scripts.evaluate_recommendations import clip_baseline, metrics
from .dataset import history_before
from .features import POSITIVES, image_features, prior_interests, user_features

MODELS = ("Category baseline", "CLIP baseline", "Phase 4 adaptive", "Phase 5 two-tower")


def held_out_cases(data, cutoff, spec):
    catalog = {image["id"]: image for image in data.images}
    for events, initial_interests in data.histories:
        history = history_before(events, cutoff)
        exposed = {event.image_id for event in history}
        candidates = [image for image in data.images if image["id"] not in exposed]
        holdout = (event for event in events if event.occurred_at >= cutoff)
        relevant = {event.image_id for event in active_signals(holdout, POSITIVES)} & (catalog.keys() - exposed)
        if not relevant:
            continue
        interests = initial_interests if initial_interests is not None else prior_interests(history, catalog)
        features = user_features(history, data.embeddings, interests, cutoff, spec)
        if features is not None:
            yield history, interests, candidates, relevant, features


def evaluate(data, model, test_at, k):
    import torch

    totals = np.zeros((len(MODELS), 3))
    cases = 0
    with torch.inference_mode():
        vectors = model.encode_image(torch.from_numpy(np.stack([
            image_features(image, data.embeddings[image["id"]], model.spec) for image in data.images
        ])))
        index = {image["id"]: row for row, image in enumerate(data.images)}
        for history, interests, candidates, relevant, features in held_out_cases(data, test_at, model.spec):
            category = [image["id"] for image in sorted(candidates, key=lambda image: image["category"] not in interests)]
            clip = clip_baseline(candidates, data.embeddings, history)
            adaptive = [image["id"] for image in rank_images(
                candidates, data.embeddings, history, interests, test_at, k
            )]
            user = model.encode_user(torch.from_numpy(features))
            values = (vectors @ user).numpy()
            learned_scores = {image["id"]: float(values[index[image["id"]]]) for image in candidates}
            learned = [image["id"] for image in rank_images(
                candidates, data.embeddings, history, interests, test_at, k,
                learned_scores=learned_scores, learned_source=data.source,
            )]
            for totals_row, ranked in zip(totals, (category, clip, adaptive, learned)):
                recall, ndcg = metrics(ranked, relevant, k)
                totals_row += (recall, ndcg, float(recall > 0))
            cases += 1
    return dict(zip(MODELS, totals / cases)) if cases else {}, cases
