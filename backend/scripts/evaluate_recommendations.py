import argparse
from collections import Counter
from math import log2

import numpy as np

from ..database import DB_PATH, database
from ..image_ai.settings import EMBEDDING_DIM
from ..image_ai.vectors import normalize_vectors
from ..recommendations.catalog import read_embeddings
from ..recommendations.events import Event
from ..recommendations.training_consent import eligible_history, training_scope
from ..recommendations.ranking import active_signals, rank_images
from ..recommendations.settings import DAY

MODELS = ("Category baseline", "CLIP baseline", "Adaptive")
POSITIVE = {"like": 1, "save": 1}


def chronological_split(events):
    ordered = sorted(events, key=lambda event: event.occurred_at)
    if len(ordered) < 2:
        return [], ordered
    cutoff = ordered[int(len(ordered) * 0.7)].occurred_at
    return (
        [event for event in ordered if event.occurred_at < cutoff],
        [event for event in ordered if event.occurred_at >= cutoff],
    )


def metrics(ranked, relevant, k):
    positions = [index for index, image_id in enumerate(ranked[:k]) if image_id in relevant]
    ideal = sum(1 / log2(index + 2) for index in range(min(k, len(relevant))))
    return len(positions) / len(relevant), sum(1 / log2(index + 2) for index in positions) / ideal


def clip_baseline(candidates, embeddings, training):
    liked = dict.fromkeys(event.image_id for event in active_signals(training, POSITIVE))
    vectors = [embeddings[image_id] for image_id in liked if image_id in embeddings]
    if not vectors:
        return [image["id"] for image in candidates]
    average = np.mean(vectors, axis=0)
    return [image["id"] for image in sorted(
        candidates, key=lambda image: -float(embeddings[image["id"]] @ average) if image["id"] in embeddings else 2,
    )]


def evaluate(images, embeddings, histories, k):
    totals = {name: np.zeros(2) for name in MODELS}
    catalog = {image["id"]: image for image in images}
    eligible = 0
    for events, initial_interests in histories:
        training, test = chronological_split(events)
        if not training:
            continue
        exposed = {event.image_id for event in training}
        candidates = [image for image in images if image["id"] not in exposed]
        relevant = {event.image_id for event in active_signals(test, POSITIVE)} & (catalog.keys() - exposed)
        if not relevant:
            continue
        # Stored interests do not have historical timestamps. Infer a shared
        # category prior from training positives when the initial choices are unknown.
        interests = initial_interests
        if interests is None:
            categories = Counter(catalog[event.image_id]["category"]
                                 for event in active_signals(training, POSITIVE)
                                 if event.image_id in catalog)
            interests = {category for category, _ in categories.most_common(2)}
        baseline = [image["id"] for image in sorted(candidates, key=lambda image: image["category"] not in interests)]
        clip = clip_baseline(candidates, embeddings, training)
        adaptive = [image["id"] for image in rank_images(
            candidates, embeddings, training, interests, training[-1].occurred_at, k
        )]
        for name, ranked in zip(MODELS, (baseline, clip, adaptive)):
            totals[name] += metrics(ranked, relevant, k)
        eligible += 1
    return {name: values / eligible for name, values in totals.items()} if eligible else {}, eligible


def simulated_data(seed):
    """Generate a fixed synthetic catalog with separate subject and medium signals."""
    rng = np.random.default_rng(seed)
    subjects = [f"Subject {index}" for index in range(6)]
    styles = rng.normal(size=(4, EMBEDDING_DIM))
    subject_vectors = rng.normal(size=(len(subjects), EMBEDDING_DIM))
    images, embeddings, image_styles = [], {}, {}
    for subject_index, subject in enumerate(subjects):
        for style, style_vector in enumerate(styles):
            for _ in range(6):
                image_id = len(images) + 1
                images.append({"id": image_id, "title": f"Simulated artwork {image_id}", "category": subject})
                embeddings[image_id] = normalize_vectors(
                    style_vector + 0.65 * subject_vectors[subject_index] + 0.42 * rng.normal(size=EMBEDDING_DIM)
                )
                image_styles[image_id] = style
    rng.shuffle(images)

    histories = []
    for _ in range(60):
        interests = set(rng.choice(subjects, size=2, replace=False))
        first, second = rng.choice(len(styles), size=2, replace=False)
        unused = list(images)
        events = []
        days = np.concatenate((np.linspace(100, 55, 9), np.linspace(18, 0, 11)))
        for index, age in enumerate(days):
            # Artists shift medium, while some clicks still fall outside their current taste.
            style = first if index < 9 else second
            strength = np.array([
                (4 if image_styles[image["id"]] == style else 1) * (2 if image["category"] in interests else 1)
                for image in unused
            ])
            chosen = unused.pop(int(rng.choice(len(unused), p=strength / strength.sum())))
            kind = rng.choice(("like", "save", "detail_view", "impression"), p=(0.37, 0.46, 0.12, 0.05))
            events.append(Event(chosen["id"], kind, (110 - age) * DAY))
        histories.append((events, interests))
    return images, embeddings, histories


def stored_data():
    if not DB_PATH.is_file():
        return [], {}, []
    with database() as db:
        db.execute("BEGIN")
        migrated = db.execute("SELECT 1 FROM sqlite_master WHERE name = 'interaction_events'").fetchone()
        if not migrated:
            return [], {}, []
        eligible, consenting = training_scope(db)
        images = [dict(row) for row in db.execute("SELECT id, title, category FROM images ORDER BY position, id")
                  if row["id"] in eligible]
        embeddings = {i: vector for i, vector in read_embeddings(db).items() if i in eligible}
        histories = eligible_history(db, eligible, consenting)
        if not any(events for events, _ in histories):
            raise ValueError("No eligible recorded interactions. Opt in first or use simulated histories.")
    return images, embeddings, histories


def main():
    parser = argparse.ArgumentParser(description="Evaluate VibeBoard recommendations with chronological holdouts.")
    parser.add_argument("--history", choices=("simulated", "stored"), default="simulated")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--k", type=int, default=5)
    args = parser.parse_args()
    if args.k < 1 or args.seed < 0:
        parser.error("--k must be positive and --seed non-negative")
    if args.history == "simulated":
        data = simulated_data(args.seed)
        print(f"Simulated catalog, embeddings, and user histories (seed {args.seed}).")
    else:
        data = stored_data()
        print("Stored local interaction histories and current gallery embeddings.")
    results, eligible = evaluate(*data, args.k)
    print(f"Chronological 70/30 split · eligible histories: {eligible}/{len(data[2])}")
    if not eligible:
        print("No histories have unseen likes or saves in the test period.")
        return
    print(f'{"Model":20} {"Recall@" + str(args.k):>10} {"NDCG@" + str(args.k):>10}')
    for name, (recall, ndcg) in results.items():
        print(f"{name:20} {recall:10.4f} {ndcg:10.4f}")


if __name__ == "__main__":
    main()
