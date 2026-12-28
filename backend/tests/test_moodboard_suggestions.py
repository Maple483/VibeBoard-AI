from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import numpy as np
from fastapi.testclient import TestClient

from backend import database
from backend.image_ai.settings import EMBEDDING_DIM, MODEL_NAME, MODEL_REVISION, TAG_SET_ID
from backend.main import app

MOUNTAINS = 850001003
ALPINE = 850001004
CARTOON = 850001001
FLOWERS = 850001007


class MoodboardSuggestionTests(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.enterContext(patch.object(database, "DB_PATH", Path(directory.name) / "moodboards.sqlite3"))
        self.client = self.enterContext(TestClient(app))

    def create(self, name, *images):
        response = self.client.post("/api/moodboards", json={"name": name})
        response.raise_for_status()
        board = response.json()
        for image in images:
            self.client.put(f"/api/moodboards/{board['id']}/images/{image}").raise_for_status()
        return board

    def suggestions(self):
        response = self.client.get(f"/api/moodboards/suggestions/{MOUNTAINS}")
        response.raise_for_status()
        self.assertEqual(response.headers["cache-control"], "no-store")
        return response.json()

    def test_metadata_and_name_fallback_with_saved_and_weak_matches(self):
        landscape = self.create("Landscape sketches", ALPINE)
        named = self.create("Mountain inspiration")
        saved = self.create("Mountain sketches saved here", MOUNTAINS)
        other = self.create("Weekend ideas", CARTOON)
        result = self.suggestions()
        self.assertEqual([item["id"] for item in result["suggested"]], [landscape["id"], named["id"]])
        self.assertIn("mountain landscape", result["suggested"][0]["explanation"])
        self.assertTrue(result["suggested"][0]["cover_url"])
        self.assertIsNone(result["suggested"][1]["cover_url"])
        self.assertEqual({b["id"] for b in result["boards"]}, {landscape["id"], named["id"], saved["id"], other["id"]})
        self.assertEqual([b["id"] for b in result["boards"] if b["already_saved"]], [saved["id"]])

    def test_visual_signal_ranks_boards_and_caps_results(self):
        visual = self.create("Weekend folder", CARTOON)
        weak = self.create("Other folder", FLOWERS)
        for i in range(4):
            self.create(f"Mountain refs {i}")
        with database.database() as db:
            for image, index in ((MOUNTAINS, 0), (CARTOON, 0), (FLOWERS, 1)):
                vector = np.eye(1, EMBEDDING_DIM, index, dtype="<f4")[0].tobytes()
                db.execute("INSERT INTO image_embeddings VALUES (?, ?, ?, ?, ?, ?)",
                           (image, MODEL_NAME, MODEL_REVISION, str(image), TAG_SET_ID, vector))
        result = self.suggestions()
        self.assertEqual(len(result["suggested"]), 3)
        self.assertEqual(result["suggested"][0]["id"], visual["id"])
        self.assertIn("visually similar", result["suggested"][0]["explanation"])
        self.assertNotIn(weak["id"], {item["id"] for item in result["suggested"]})

    def test_creation_and_saving_only_on_explicit_requests(self):
        self.assertEqual(self.suggestions(), {"boards": [], "suggested": []})
        self.assertEqual(self.client.get("/api/moodboards/suggestions/1").status_code, 404)
        board = self.create("  My mountain studies  ")
        self.assertEqual(board["name"], "My mountain studies")
        self.assertEqual(self.suggestions()["suggested"][0]["id"], board["id"])
        base = f"/api/moodboards/{board['id']}"
        self.assertEqual(self.client.get(base).json()["images"], [])
        for _ in range(2):
            self.client.put(f"{base}/images/{MOUNTAINS}").raise_for_status()
        self.assertEqual([item["id"] for item in self.client.get(base).json()["images"]], [MOUNTAINS])
        self.assertEqual(self.suggestions()["suggested"], [])
        with database.database() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM interaction_events WHERE kind='save'").fetchone()[0], 1)
