from dataclasses import asdict
from pathlib import Path
from tempfile import NamedTemporaryFile

import torch
from torch import nn
from torch.nn import functional as F

from ..image_ai.settings import EMBEDDING_DIM, MODEL_NAME, MODEL_REVISION
from .features import FEATURE_VERSION, FeatureSpec

MODEL_FORMAT = 2


class TwoTower(nn.Module):
    def __init__(self, spec, hidden_dim=64, output_dim=32):
        super().__init__()
        self.spec = spec
        self.hidden_dim = hidden_dim
        self.output_dim = output_dim
        self.user_tower = nn.Sequential(nn.Linear(spec.user_dim, hidden_dim), nn.ReLU(), nn.Linear(hidden_dim, output_dim))
        self.image_tower = nn.Sequential(nn.Linear(spec.image_dim, hidden_dim), nn.ReLU(), nn.Linear(hidden_dim, output_dim))

    def encode_user(self, users):
        return F.normalize(self.user_tower(users), dim=-1)

    def encode_image(self, images):
        return F.normalize(self.image_tower(images), dim=-1)

    def forward(self, users, images):
        # Each user is paired with one positive and its sampled competitors.
        return (self.encode_user(users).unsqueeze(1) * self.encode_image(images)).sum(dim=-1)


def save_checkpoint(path, model, training):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "format_version": MODEL_FORMAT,
        "feature_version": FEATURE_VERSION,
        "clip_model": MODEL_NAME,
        "clip_revision": MODEL_REVISION,
        "clip_dimensions": EMBEDDING_DIM,
        "spec": asdict(model.spec),
        "hidden_dim": model.hidden_dim,
        "output_dim": model.output_dim,
        "training": training,
        "weights": model.state_dict(),
    }
    with NamedTemporaryFile(dir=path.parent, delete=False, suffix=".pt") as file:
        temporary = Path(file.name)
    try:
        torch.save(payload, temporary)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def load_checkpoint(path):
    data = torch.load(path, map_location="cpu", weights_only=True)
    expected = {
        "format_version": MODEL_FORMAT, "feature_version": FEATURE_VERSION,
        "clip_model": MODEL_NAME, "clip_revision": MODEL_REVISION, "clip_dimensions": EMBEDDING_DIM,
    }
    if not isinstance(data, dict) or any(data.get(key) != value for key, value in expected.items()):
        raise ValueError("Incompatible two-tower checkpoint or CLIP version.")
    if data["training"]["source"] not in ("stored", "simulated"):
        raise ValueError("Unknown checkpoint training data source.")
    spec = FeatureSpec(tuple(data["spec"]["categories"]), tuple(data["spec"]["media"]))
    model = TwoTower(spec, data["hidden_dim"], data["output_dim"])
    model.load_state_dict(data["weights"], strict=True)
    return model.eval(), data["training"]
