import importlib.util
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
from fastapi.testclient import TestClient

from backend import database
from backend.image_ai.settings import EMBEDDING_DIM, MODEL_NAME, MODEL_REVISION, TAG_SET_ID
from backend.main import app
from backend.recommendations.events import Event
from backend.two_tower.dataset import Dataset, build_examples, history_before, sample_negatives, split_boundaries
from backend.two_tower.evaluation import held_out_cases
from backend.two_tower.features import FeatureSpec, catalog_signature, image_features, user_features
from backend.recommendations.catalog import read_embeddings

HAS_TORCH = importlib.util.find_spec("torch") is not None


def basis(index):
    vector = np.zeros(EMBEDDING_DIM, dtype=np.float32)
    vector[index] = 1
    return vector


def fixture():
    images = [{"id": index, "title": str(index), "category": "Nature", "medium": "Watercolor"}
              for index in range(1, 10)]
    embeddings = {image["id"]: basis(image["id"]) for image in images}
    return images, embeddings


class DatasetTests(unittest.TestCase):
    def test_prefix_excludes_target_same_time_and_future(self):
        images, embeddings = fixture()
        spec = FeatureSpec.from_catalog(images)
        events = [
            Event(1, "like", 10), Event(2, "save", 20), Event(3, "like", 30),
            Event(1, "save", 40), Event(4, "save", 40), Event(5, "like", 50),
        ]
        self.assertEqual(history_before(events, 40, exclude=1), events[1:3])
        data = Dataset(images, embeddings, [(events, {"Nature"})], "simulated")
        users, candidates = build_examples(data, spec, 40, 45, 3, 42)
        self.assertEqual(users.shape, (2, spec.user_dim))
        self.assertEqual(candidates[0, 0], 1)
        np.testing.assert_array_equal(users[0, :EMBEDDING_DIM], basis(3))
        np.testing.assert_array_equal(users[0, EMBEDDING_DIM:2 * EMBEDDING_DIM], basis(2))
        self.assertFalse({1, 2, 3} & set(candidates[0, 1:]))
        clean = Dataset(images, embeddings, [(events[:4], {"Nature"})], "simulated")
        check, _ = build_examples(clean, spec, 40, 45, 3, 42)
        np.testing.assert_array_equal(check[0], users[0])

    def test_negative_samples_are_unique_unknown_and_reproducible(self):
        items = range(1, 10)
        negatives = sample_negatives(items, {2, 3}, 1, 4, np.random.default_rng(17))
        self.assertEqual(negatives, sample_negatives(items, {2, 3}, 1, 4, np.random.default_rng(17)))
        self.assertEqual(len(set(negatives)), 4)
        self.assertFalse(set(negatives) & {1, 2, 3})
        self.assertIsNone(sample_negatives(items, set(items), 1, 1, np.random.default_rng(17)))

    def test_chronological_evaluation_uses_unseen_same_catalog(self):
        images, embeddings = fixture()
        spec = FeatureSpec.from_catalog(images)
        events = [Event(i, "like" if i != 3 else "impression", i * 10) for i in range(1, 8)]
        # Repeated positives in the test period must be removed from the relevant set.
        events.append(Event(1, "save", 71))
        val_at, test_at = split_boundaries([(events, None)])
        self.assertLess(val_at, test_at)
        data = Dataset(images, embeddings, [(events, None)], "stored")
        history, interests, candidates, relevant, features = next(held_out_cases(data, 50, spec))
        self.assertTrue(all(event.occurred_at < 50 for event in history))
        self.assertEqual(interests, {"Nature"})
        self.assertEqual(relevant, {5, 6, 7})
        self.assertEqual([image["id"] for image in candidates], [5, 6, 7, 8, 9])
        expected = user_features(history, embeddings, interests, 50, spec)
        np.testing.assert_array_equal(features, expected)


class FeedTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.model_path = self.root / "demo.pt"
        patch_db = patch.object(database, "DB_PATH", self.root / "feed.sqlite3")
        patch_db.start()
        self.addCleanup(patch_db.stop)
        environment = patch.dict(os.environ, {"VIBEBOARD_MODEL_PATH": str(self.model_path), "YOUTUBE_API_KEY": ""})
        environment.start()
        self.addCleanup(environment.stop)

    def warm_profile(self, client):
        with database.database() as db:
            db.executemany("INSERT INTO image_embeddings VALUES (?, ?, ?, 'fixture', ?, ?)", [
                (775201, MODEL_NAME, MODEL_REVISION, TAG_SET_ID, basis(1).tobytes()),
                (1366919, MODEL_NAME, MODEL_REVISION, TAG_SET_ID, basis(2).tobytes()),
                (167698, MODEL_NAME, MODEL_REVISION, TAG_SET_ID, basis(3).tobytes()),
            ])
        client.put("/api/images/775201/like").raise_for_status()
        client.put("/api/images/1366919/like").raise_for_status()

    def test_missing_checkpoint_uses_adaptive_feed_without_loading_torch(self):
        with TestClient(app) as client:
            self.warm_profile(client)
            with patch.dict("sys.modules", {"backend.two_tower.model": None}):
                results = client.get("/api/recommendations?limit=5").json()
            self.assertEqual({card["recommendation_mode"] for card in results}, {"adaptive"})

    @unittest.skipUnless(HAS_TORCH, "Optional PyTorch dependency is unavailable")
    def test_cold_learned_and_incompatible_modes(self):
        import torch

        from backend.two_tower.model import TwoTower, save_checkpoint

        spec = FeatureSpec(("Nature",), ("Photography",))
        model = TwoTower(spec)
        with TestClient(app) as client:
            self.assertEqual(client.get("/api/recommendations?limit=1").json()[0]["recommendation_mode"], "adaptive")
            self.warm_profile(client)
            with database.database() as db:
                catalog = [dict(row) for row in db.execute("SELECT id, category, medium FROM images")]
                signature = catalog_signature(catalog, read_embeddings(db))
            save_checkpoint(self.model_path, model, {"source": "simulated", "catalog_signature": signature})
            cards = client.get("/api/recommendations?limit=5").json()
            self.assertEqual(cards[0]["id"], 167698)
            self.assertEqual(cards[0]["recommendation_mode"], "learned")
            self.assertEqual(cards[0]["recommendation_training_source"], "simulated")
            self.assertIn("two-tower model", cards[0]["recommendation_reason"])
            self.assertTrue(any(card["recommendation_mode"] == "adaptive" for card in cards))
            with database.database() as db:
                db.execute("INSERT INTO image_embeddings VALUES (?, ?, ?, 'fixture', ?, ?)",
                           (1252890, MODEL_NAME, MODEL_REVISION, TAG_SET_ID, basis(4).tobytes()))
            with self.assertLogs("backend.two_tower.serving", level="WARNING"):
                cards = client.get("/api/recommendations?limit=5").json()
            self.assertEqual({card["recommendation_mode"] for card in cards}, {"adaptive"})
            payload = torch.load(self.model_path, weights_only=True)
            payload["clip_revision"] = "not-the-current-clip-checkpoint"
            torch.save(payload, self.model_path)
            with self.assertLogs("backend.two_tower.serving", level="WARNING"):
                cards = client.get("/api/recommendations?limit=5").json()
            self.assertEqual({card["recommendation_mode"] for card in cards}, {"adaptive"})


@unittest.skipUnless(HAS_TORCH, "Optional PyTorch dependency is unavailable")
class TowerTests(unittest.TestCase):
    def test_normalized_output_dot_product_and_checkpoint_roundtrip(self):
        import torch

        from backend.two_tower.model import TwoTower, load_checkpoint, save_checkpoint

        images, embeddings = fixture()
        spec = FeatureSpec.from_catalog(images)
        torch.manual_seed(42)
        model = TwoTower(spec, hidden_dim=16, output_dim=12)
        users = torch.randn(2, spec.user_dim)
        items = torch.from_numpy(np.stack([image_features(image, embeddings[image["id"]], spec)
                                          for image in images[:3]])).repeat(2, 1, 1)
        users_out, items_out = model.encode_user(users), model.encode_image(items)
        self.assertEqual(users_out.shape, (2, 12))
        self.assertEqual(items_out.shape, (2, 3, 12))
        torch.testing.assert_close(users_out.norm(dim=-1), torch.ones(2))
        torch.testing.assert_close(items_out.norm(dim=-1), torch.ones(2, 3))
        scores = torch.einsum("bd,bcd->bc", users_out, items_out)
        torch.testing.assert_close(model(users, items), scores)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "checkpoint.pt"
            save_checkpoint(path, model, {"source": "stored"})
            loaded, config = load_checkpoint(path)
            self.assertEqual(config["source"], "stored")
            self.assertEqual(loaded.spec, spec)
            torch.testing.assert_close(loaded(users, items), scores)


if __name__ == "__main__":
    unittest.main()
