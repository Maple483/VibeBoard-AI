import json
from dataclasses import dataclass
from hashlib import sha256
from sqlite3 import OperationalError

import numpy as np

from .. import database as store
from ..recommendations.catalog import read_embeddings
from ..recommendations.events import Event
from ..recommendations.training_consent import eligible_history, training_scope
from ..recommendations.settings import DAY
from .features import POSITIVES, FeatureSpec, prior_interests, user_features

SIMULATION_START = 1_700_000_000


@dataclass
class Dataset:
    images: list
    embeddings: dict
    histories: list
    source: str
    eligible_only: bool = False
    consenting_users: tuple = ()

    @property
    def signature(self):
        digest = sha256()
        for image in self.images:
            digest.update(json.dumps(image, sort_keys=True).encode())
            digest.update(self.embeddings[image["id"]].tobytes())
        for events, interests in self.histories:
            digest.update(json.dumps([[(e.image_id, e.kind, e.occurred_at) for e in events],
                                      sorted(interests) if interests is not None else None]).encode())
        return digest.hexdigest()


def simulated_histories(images, embeddings, seed, users):
    rng = np.random.default_rng(seed)
    categories = sorted({image["category"] for image in images})
    vectors = np.stack([embeddings[image["id"]] for image in images])
    length = min(20, len(images) - 4)
    histories = []
    for _ in range(users):
        interests = set(rng.choice(categories, size=min(2, len(categories)), replace=False))
        anchor, newer = rng.choice(len(images), size=2, replace=False)
        affinities = vectors @ vectors[[anchor, newer]].T
        prior = np.array([image["category"] in interests for image in images], dtype=float)
        available = list(range(len(images)))
        events = []
        for step in range(length):
            style = int(step >= length * 0.45)
            weights = np.exp(7 * affinities[available, style] + 1.1 * prior[available])
            position = int(rng.choice(len(available), p=weights / weights.sum()))
            image = images[available.pop(position)]
            kind = rng.choice(("like", "save", "detail_view", "impression"), p=(0.38, 0.44, 0.13, 0.05))
            events.append(Event(image["id"], str(kind), SIMULATION_START + step * DAY))
        histories.append((events, interests))
    return histories


def load_dataset(source, seed, users):
    if not store.DB_PATH.is_file():
        raise ValueError("Generate CLIP embeddings in the app database before training.")
    try:
        with store.database() as db:
            db.execute("BEGIN")
            eligible, users_with_consent = training_scope(db)
            embeddings = {image_id: vector for image_id, vector in read_embeddings(db).items() if image_id in eligible}
            images = [dict(row) for row in db.execute("""
                SELECT id, title, category, medium FROM images ORDER BY position, id
            """) if row["id"] in embeddings]
            histories = []
            if source == "stored":
                histories = eligible_history(db, embeddings, users_with_consent)
                if not any(events for events, _ in histories):
                    raise ValueError("No eligible recorded interactions. Opt in and interact with eligible artwork, or use simulated histories.")
    except OperationalError as error:
        raise ValueError("Start the app once and generate CLIP embeddings before training.") from error
    if len(images) < 10:
        raise ValueError("At least 10 eligible and compatible gallery embeddings are required for training and evaluation.")
    if source == "simulated":
        histories = simulated_histories(images, embeddings, seed, users)
    return Dataset(images, embeddings, histories, source, True, users_with_consent)


def split_boundaries(histories):
    dates = sorted(event.occurred_at for events, _ in histories for event in events)
    if len(set(dates)) < 3:
        raise ValueError("Training needs interactions at multiple timestamps.")
    validation, test = dates[int(0.70 * len(dates))], dates[int(0.85 * len(dates))]
    if dates[0] == validation or validation == test:
        raise ValueError("Too few distinct interaction periods for chronological splits.")
    return validation, test


def history_before(events, cutoff, exclude=None):
    return [event for event in events if event.occurred_at < cutoff and event.image_id != exclude]


def sample_negatives(image_ids, observed, target, count, rng):
    unknown = [image_id for image_id in image_ids if image_id != target and image_id not in observed]
    if len(unknown) < count:
        return None
    return tuple(int(image_id) for image_id in rng.choice(unknown, size=count, replace=False))


def build_examples(data, spec: FeatureSpec, start, end, negatives, seed):
    catalog = {image["id"]: image for image in data.images}
    rng = np.random.default_rng(seed)
    users, items = [], []
    for events, interests in data.histories:
        for target in events:
            if target.kind not in POSITIVES or target.image_id not in catalog or not start <= target.occurred_at < end:
                continue
            history = history_before(events, target.occurred_at, exclude=target.image_id)
            observed = {event.image_id for event in history}
            others = sample_negatives(catalog, observed, target.image_id, negatives, rng)
            if others is None:
                continue
            known_interests = interests if interests is not None else prior_interests(history, catalog)
            user = user_features(history, data.embeddings, known_interests, target.occurred_at, spec)
            if user is not None:
                users.append(user)
                items.append((target.image_id, *others))
    return np.array(users, dtype=np.float32), np.array(items, dtype=np.int64)
