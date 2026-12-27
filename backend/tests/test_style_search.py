import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import numpy as np
from fastapi.testclient import TestClient

from backend import database
from backend.image_ai.settings import EMBEDDING_DIM, MODEL_NAME, MODEL_REVISION, TAG_SET_ID
from backend.main import app


class StyleSearchTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        db_path = patch.object(database, "DB_PATH", Path(directory.name) / "styles.sqlite3")
        db_path.start()
        self.addCleanup(db_path.stop)
        key = patch.dict("os.environ", {"YOUTUBE_API_KEY": ""})
        key.start()
        self.addCleanup(key.stop)
        self.client = self.enterContext(TestClient(app))

    def get(self, style="All", q=""):
        response = self.client.get("/api/images", params={"style": style, "q": q})
        response.raise_for_status()
        return response.json()

    def test_styles_and_subjects_combine_without_changing_photographs(self):
        cases = {
            ("Mandala", "Flower"): [850000001],
            ("Pencil Sketch", "Portrait"): [850000002],
            ("Oil Pastel", "Mountains"): [850000003],
            ("Watercolor", "Forest"): [850000005],
            ("Digital Art", "Cyberpunk City"): [850000007],
            ("Acrylic", "Waterfall"): [850000006],
        }
        for (style, subject), expected in cases.items():
            with self.subTest(style=style, subject=subject):
                self.assertEqual([image["id"] for image in self.get(style, subject)], expected)
        self.assertEqual(self.get("Oil Pastel", "missing-subject"), [])
        self.assertEqual(self.get("Unknown style"), [])
        mountain = self.get("oil pastel", "Yosemite")[0]
        self.assertEqual(mountain["styles"], ["Oil Pastel", "Digital Art"])
        self.assertEqual(mountain["license"], "CC BY-SA 4.0")
        self.assertIn(850000003, [image["id"] for image in self.get("Digital Art")])
        all_mountains = self.get(q="mountains")
        self.assertIn(850000003, [image["id"] for image in all_mountains])
        self.assertEqual(next(item for item in all_mountains if item["id"] == 1366919)["styles"], [])

    def test_semantic_fallback_enforces_style_and_returns_empty_for_low_score(self):
        vector = np.zeros(EMBEDDING_DIM, dtype=np.float32)
        vector[0] = 1
        with database.database() as db:
            db.executemany("INSERT INTO image_embeddings VALUES (?, ?, ?, 'test', ?, ?)", [
                (850000003, MODEL_NAME, MODEL_REVISION, TAG_SET_ID, vector.tobytes()),
                (850000005, MODEL_NAME, MODEL_REVISION, TAG_SET_ID, vector.tobytes()),
            ])
        with patch("backend.artwork.search.text_encoder", return_value=Mock()) as encoder:
            encoder.return_value.encode_text.return_value = [vector]
            self.assertEqual([image["id"] for image in self.get("Oil Pastel", "hills by a forest")], [850000003])
            encoder.return_value.encode_text.return_value = [-vector]
            self.assertEqual(self.get("Oil Pastel", "hills by a forest"), [])

    def test_tutorials_keep_style_and_label_same_medium_fallback(self):
        def tutorials(image_id):
            response = self.client.get(f"/api/images/{image_id}/tutorials")
            response.raise_for_status()
            return response.json()["tutorials"]

        mountain = tutorials(850000003)
        self.assertEqual({video["id"] for video in mountain}, {"GYd43msja6Q", "sGuFQ_7zKUQ"})
        self.assertTrue(all(video["match_type"] == "exact" for video in mountain))
        mandala = tutorials(850000001)
        self.assertEqual([video["id"] for video in mandala], ["qjXyrPq3nOc"])
        self.assertEqual(mandala[0]["match_type"], "exact")
        portrait = tutorials(850000004)
        self.assertEqual([video["id"] for video in portrait], ["vxncxgXUStw"])
        self.assertEqual(portrait[0]["match_type"], "related_technique")

    def test_migration_backfills_imported_metadata_and_keeps_saved_data(self):
        with database.database() as db:
            image = self.get("Pencil Sketch")[0]
            db.execute("UPDATE images SET styles = '[]', subjects = '[]', tags = '[]' WHERE id = ?", (image["id"],))
            db.execute("""
                INSERT INTO images (title, category, url, attribution, source_url, shape, position, medium)
                VALUES ('Watercolor in the Woods', 'Nature', '/existing.jpg', 'Artist', '', 0, 100, 'Watercolour')
            """)
            artwork = db.execute("SELECT id FROM images WHERE url = '/existing.jpg'").fetchone()["id"]
            db.execute("INSERT INTO likes VALUES (?, ?)", (database.DEMO_USER, artwork))
            for field in ("styles", "subjects", "tags"):
                db.execute(f"ALTER TABLE images DROP COLUMN {field}")
        database.initialize()
        migrated = next(image for image in self.get("Watercolor", "forest") if image["id"] == artwork)
        self.assertTrue(migrated["liked"])
        self.assertEqual(migrated["subjects"], ["forest"])
