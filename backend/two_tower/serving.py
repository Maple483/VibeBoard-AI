import logging
from pathlib import Path
from threading import Lock

import numpy as np

from .features import MIN_POSITIVE_IMAGES, POSITIVES, catalog_signature, image_features, user_features
from ..recommendations.ranking import active_signals
from ..recommendations.settings import DAY, DEFAULTS
from ..recommendations.training_consent import TRAINING_POLICY

logger = logging.getLogger(__name__)


class LearnedRecommender:
    def __init__(self, path):
        self.path = Path(path)
        self.lock = Lock()
        self.stamp = None
        self.loaded = None
        self.warned_catalog = None

    def checkpoint(self):
        try:
            stat = self.path.stat()
        except OSError:
            return None
        stamp = (stat.st_mtime_ns, stat.st_size)
        with self.lock:
            if stamp != self.stamp:
                self.stamp = stamp
                self.loaded = None
                try:
                    from .model import load_checkpoint

                    self.loaded = load_checkpoint(self.path)
                except Exception as error:
                    # An optional checkpoint must not take the baseline feed offline.
                    logger.warning("Using adaptive recommendations because the checkpoint could not load (%s).",
                                   type(error).__name__)
            return self.loaded

    def score(self, images, embeddings, events, interests, now, *, category="", scope=None):
        recent = [event for event in events if now - DEFAULTS.history_days * DAY <= event.occurred_at <= now]
        active = {event.image_id for event in active_signals(recent, POSITIVES) if event.image_id in embeddings}
        available = [image for image in images if image["id"] in embeddings
                     and (not category or category == image["category"])]
        if len(active) < MIN_POSITIVE_IMAGES or not available:
            return {}, None
        checkpoint = self.checkpoint()
        if checkpoint is None:
            return {}, None

        try:
            import torch

            model, training = checkpoint
            policy = training.get("training_policy")
            training_images = images
            if policy is not None:
                if scope is None or policy != TRAINING_POLICY:
                    return {}, None
                eligible, consenting = scope
                if training["source"] == "stored" and tuple(training.get("consenting_users", ())) != consenting:
                    return {}, None
                training_images = [image for image in images if image["id"] in eligible]
            signature = catalog_signature(training_images, embeddings)
            if training.get("catalog_signature") != signature:
                warning = (self.stamp, signature)
                if self.warned_catalog != warning:
                    logger.warning("Using adaptive recommendations because the embedded gallery changed. Retrain the two-tower model.")
                    self.warned_catalog = warning
                return {}, None
            features = user_features(recent, embeddings, interests, now, model.spec)
            if features is None:
                return {}, None
            items = np.stack([image_features(image, embeddings[image["id"]], model.spec) for image in available])
            with torch.inference_mode():
                user = model.encode_user(torch.from_numpy(features))
                scores = model.encode_image(torch.from_numpy(items)) @ user
            values = scores.numpy()
            if not np.isfinite(values).all():
                raise ValueError("Non-finite learned scores.")
            return {image["id"]: float(value) for image, value in zip(available, values)}, training["source"]
        except Exception as error:
            logger.warning("Using adaptive recommendations because learned scoring failed (%s).", type(error).__name__)
            return {}, None
