import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

import numpy as np
from fastapi.testclient import TestClient

from backend import database
from backend.image_ai.settings import EMBEDDING_DIM, MODEL_NAME, MODEL_REVISION, TAG_SET_ID
from backend.image_ai.vectors import normalize_vectors
from backend.main import app
from backend.recommendations.events import Event
from backend.recommendations.ranking import build_preference, rank_images
from backend.recommendations.settings import DAY, DEFAULTS
from backend.scripts.evaluate_recommendations import chronological_split, evaluate, metrics

NOW = 200 * DAY
FOREST = 775201
MOUNTAINS = 1366919


def vector(*parts):
    values = np.zeros(EMBEDDING_DIM, dtype=np.float32)
    values[:len(parts)] = parts
    return normalize_vectors(values)


def image(image_id, category):
    return {"id": image_id, "title": f"Artwork {image_id}", "category": category}


class RecommendationModelTests(unittest.TestCase):
    def test_recent_signals_dominate_and_vector_is_normalized(self):
        recent = Event(1, "like", NOW - DAY)
        old = Event(2, "like", NOW - (DEFAULTS.half_life_days + 1) * DAY)
        impressions = [Event(3, "impression", NOW)] * 20
        preference = build_preference(
            [old, recent, *impressions, Event(3, "save", NOW + DAY)],
            {1: vector(1, 0), 2: vector(0, 1), 3: vector(0, 0, 1)}, NOW,
        )
        self.assertEqual(preference.vector.shape, (512,))
        self.assertAlmostEqual(float(np.linalg.norm(preference.vector)), 1.0, places=6)
        self.assertAlmostEqual(float(preference.vector[1] / preference.vector[0]), 0.5)
        self.assertEqual(float(preference.vector[2]), 0.0)

    def test_duplicates_and_unlikes_do_not_inflate_taste(self):
        history = [
            Event(1, "like", NOW - 3), Event(1, "unlike", NOW - 2),
            Event(2, "detail_view", NOW - 1), Event(2, "detail_view", NOW),
            Event(3, "save", NOW),
        ]
        preference = build_preference(history, {1: vector(1), 2: vector(0, 1), 3: vector(0, 0, 1)}, NOW)
        self.assertEqual(float(preference.vector[0]), 0.0)
        self.assertAlmostEqual(float(preference.vector[1] / preference.vector[2]),
                               DEFAULTS.weights["detail_view"] / DEFAULTS.weights["save"])
        self.assertEqual(len(preference.evidence), 2)
        self.assertIsNone(build_preference(history, {}, NOW))
        self.assertIsNone(build_preference([Event(1, "impression", NOW)], {1: vector(1)}, NOW))

    def test_novelty_reranking_and_explanations(self):
        catalog = [image(1, "Nature"), image(2, "Nature"), image(3, "Nature"),
                   image(4, "Space"), image(5, "Nature"), image(6, "Fashion")]
        vectors = {1: vector(1, 0), 2: vector(1, 0.03), 3: vector(1, 0.05),
                   4: vector(0.87, 0.49), 5: vector(1, 0.04)}
        events = [Event(1, "save", NOW), Event(5, "impression", NOW - DAY)]
        results = rank_images(catalog, vectors, events, set(), NOW, 3)
        self.assertEqual([item["id"] for item in results], [2, 4, 3])
        self.assertIn("Artwork 1", results[0]["recommendation_reason"])
        self.assertIn("saved", results[0]["recommendation_reason"])
        expanded = rank_images(catalog, vectors, events, set(), NOW, 6)
        self.assertEqual({item["id"] for item in expanded[-2:]}, {1, 5})
        self.assertEqual(expanded[3]["id"], 6)

    def test_chronological_evaluation_excludes_future_and_seen_images(self):
        events = [Event(1, "like", 1), Event(2, "detail_view", 2), Event(3, "save", 2),
                  Event(1, "save", 3), Event(4, "like", 4)]
        train, test = chronological_split(events)
        self.assertLess(train[-1].occurred_at, test[0].occurred_at)
        equal_times = [Event(index, "like", 1 if index < 2 else 2) for index in range(6)]
        train_tied, test_tied = chronological_split(equal_times)
        self.assertLess(train_tied[-1].occurred_at, test_tied[0].occurred_at)
        self.assertEqual(metrics([4, 1], {4}, 2), (1, 1))
        scores, eligible = evaluate([image(i, "Nature") for i in range(1, 5)], {}, [(events, {"Nature"})], 1)
        self.assertEqual(eligible, 1)
        self.assertTrue(all(tuple(value) == (1, 1) for value in scores.values()))


class RecommendationEndpointTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        db = patch.object(database, "DB_PATH", Path(directory.name) / "events.sqlite3")
        db.start()
        self.addCleanup(db.stop)

    def test_validates_deduplicates_and_times_client_events(self):
        with TestClient(app) as client, patch("backend.recommendations.events.time", return_value=NOW) as clock:
            event = {"image_id": FOREST, "kind": "impression", "event_id": str(uuid4())}
            self.assertEqual(client.post("/api/interactions", json=event).json(), {"recorded": True})
            self.assertEqual(client.post("/api/interactions", json=event).json(), {"recorded": False})
            fresh_id = {**event, "event_id": str(uuid4())}
            self.assertEqual(client.post("/api/interactions", json=fresh_id).json(), {"recorded": False})
            clock.return_value = NOW + 31 * 60
            self.assertEqual(client.post("/api/interactions", json=fresh_id).json(), {"recorded": True})
            for kind in ("detail_view", "similar_click", "tutorial_click"):
                payload = {**event, "kind": kind, "event_id": str(uuid4())}
                self.assertTrue(client.post("/api/interactions", json=payload).json()["recorded"])
                self.assertFalse(client.post("/api/interactions", json=payload).json()["recorded"])
            self.assertEqual(client.post("/api/interactions", json={**event, "image_id": 1}).status_code, 404)
            self.assertEqual(client.post("/api/interactions", json={**event, "kind": "like"}).status_code, 422)
            self.assertEqual(client.post("/api/interactions", json={**event, "event_id": "bad"}).status_code, 422)
        with database.database() as db:
            rows = db.execute("SELECT user_id, image_id, kind, occurred_at FROM interaction_events ORDER BY id").fetchall()
        self.assertEqual(len(rows), 5)
        self.assertEqual(tuple(rows[0]), (1, FOREST, "impression", NOW))
        self.assertEqual(rows[1]["occurred_at"], NOW + 31 * 60)

    def test_like_unlike_and_save_events_follow_existing_state_changes(self):
        with TestClient(app) as client:
            like_url = f"/api/images/{FOREST}/like"
            board = client.post("/api/moodboards", json={"name": "Reference"}).json()
            save_url = f"/api/moodboards/{board['id']}/images/{FOREST}"
            for method, url, key, value in (
                (client.put, like_url, "liked", True),
                (client.delete, like_url, "liked", False),
                (client.put, save_url, "saved", True),
            ):
                for _ in range(2):
                    self.assertEqual(method(url).json()[key], value)
            self.assertFalse(client.get(f"/api/images/{FOREST}").json()["liked"])
            self.assertEqual(len(client.get(f"/api/moodboards/{board['id']}").json()["images"]), 1)
        with database.database() as db:
            self.assertEqual([row[0] for row in db.execute("SELECT kind FROM interaction_events ORDER BY id")],
                             ["like", "unlike", "save"])

    def test_cold_start_and_interest_updates_without_embeddings(self):
        with TestClient(app) as client:
            for category in ("Nature", "Cyberpunk"):
                client.put("/api/interests", json={"categories": [category]})
                results = client.get("/api/recommendations?limit=4").json()
                self.assertEqual(len(results), 4)
                self.assertTrue(all(item["category"] == category for item in results))
                self.assertIn(category, results[0]["recommendation_reason"])
            client.put(f"/api/images/{FOREST}/like")
            self.assertEqual(client.get("/api/recommendations?limit=1").json()[0]["category"], "Cyberpunk")
            self.assertEqual(client.get("/api/recommendations?category=missing").json(), [])
            self.assertEqual(client.get("/api/recommendations?limit=0").status_code, 422)
            catalog = Path(__file__).resolve().parents[1] / "gallery.json"
            self.assertEqual(len(client.get("/api/images").json()), len(json.loads(catalog.read_text(encoding="utf-8"))))

    def test_real_endpoint_reranks_with_mock_clip_embeddings(self):
        with TestClient(app) as client:
            client.put("/api/interests", json={"categories": ["Fashion"]})
            self.assertEqual(client.get("/api/recommendations?limit=1").json()[0]["category"], "Fashion")
            with database.database() as db:
                db.executemany("""
                    INSERT INTO image_embeddings VALUES (?, ?, ?, 'mock', ?, ?)
                """, [(image_id, MODEL_NAME, revision, TAG_SET_ID, v.tobytes())
                      for image_id, revision, v in (
                          (FOREST, MODEL_REVISION, vector(1)),
                          (MOUNTAINS, MODEL_REVISION, vector(1, 0.1)),
                          (2466756, MODEL_REVISION, vector(0, 1)),
                          (1252890, "old-model", vector(1)),
                      )])
            board = client.post("/api/moodboards", json={"name": "Reference"}).json()
            client.put(f"/api/moodboards/{board['id']}/images/{FOREST}")
            response = client.get("/api/recommendations?limit=3")
            self.assertEqual(response.headers["cache-control"], "no-store")
            self.assertEqual(response.json()[0]["id"], MOUNTAINS)
            self.assertIn("saved", response.json()[0]["recommendation_reason"])
            self.assertNotIn(FOREST, [item["id"] for item in response.json()])


if __name__ == "__main__":
    unittest.main()
