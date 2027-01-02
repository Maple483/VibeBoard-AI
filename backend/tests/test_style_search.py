import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import numpy as np
from fastapi.testclient import TestClient

from backend import database
from backend.artwork.metadata import DISCOVERY_STYLES, gallery_metadata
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

    def test_style_onboarding_and_personalized_browse_without_clip(self):
        self.assertFalse(self.client.get("/api/interests").json()["onboarded"])
        self.assertEqual(self.client.put("/api/style-interests", json={"styles": ["All"]}).status_code, 422)
        response = self.client.put("/api/style-interests", json={"styles": ["Sketching", "Cartoon"]})
        response.raise_for_status()
        profile = self.client.get("/api/interests").json()
        self.assertEqual(set(profile["styles"]), {"Sketching", "Cartoon"})
        self.assertTrue(profile["onboarded"])
        ranked = lambda style: self.client.get("/api/images", params={"style": style, "ranked": True}).json()
        self.assertTrue(set(ranked("All")[0]["styles"]) & set(profile["styles"]))
        before = [image["id"] for image in ranked("Sketching")]
        self.client.put("/api/images/850001003/like").raise_for_status()
        after = [image["id"] for image in ranked("Sketching")]
        self.assertLess(after.index(850001004), before.index(850001004))
        self.assertEqual(set(before), set(after))
        self.assertTrue(all("Sketching" in image["styles"] for image in ranked("Sketching")))
        with database.database() as db:
            db.execute("INSERT INTO style_interests VALUES (?, 'Fashion')", (database.DEMO_USER,))
        self.assertEqual(self.client.put("/api/style-interests", json={"styles": ["Fashion"]}).status_code, 422)
        response = self.client.put("/api/style-interests", json={"styles": ["Mandala", "Watercolor", "Manga"]})
        self.assertEqual(response.json()["styles"], ["Watercolor", "Manga", "Mandala"])
        self.assertTrue(set(ranked("All")[0]["styles"]) & {"Watercolor", "Manga", "Mandala"})
        with database.database() as db:
            self.assertEqual(db.execute("SELECT 1 FROM style_interests WHERE style='Fashion'").fetchone()[0], 1)

    def test_manga_does_not_relabel_generic_cartoons(self):
        self.assertEqual(tuple(DISCOVERY_STYLES),
                         ("Watercolor", "Sketching", "Line Art", "Doodling", "Manga", "Cartoon", "Mandala"))
        self.assertEqual(self.get("Manga"), [])
        self.assertNotIn("Manga", gallery_metadata("Cartoon page", "Cartoon", "Fine Art")[0])
        self.assertIn("Manga", gallery_metadata("Manga page", "Pen and ink manga", "Fine Art")[0])
        self.assertEqual(gallery_metadata("Manga reference", "Photography", "Fine Art", styles=("Manga",))[0], "[]")
        self.assertNotIn("Watercolor", gallery_metadata("River", "Oil painting with watercolor effects",
                                                       "Fine Art", styles=("Watercolor",))[0])

    def test_discovery_examples_and_tutorial_scope(self):
        examples = [
            ("Cartoon", "animals", 850001001),
            ("Sketching", "mountains", 850001003),
            ("Line Art", "flowers", 850001007),
            ("Architectural Drawing", "buildings", 850001011),
        ]
        for style, subject, image_id in examples:
            self.assertIn(image_id, {image["id"] for image in self.get(style, subject)})
        self.assertIn(1366919, {image["id"] for image in self.get(q="mountains")})
        self.assertNotIn(1366919, {image["id"] for image in self.get("Sketching")})
        for image_id, expected in [(850001001, "MZQEkQbTrbE"), (850001009, "BMfE5I-ym6I"), (850001011, "kUNxVtS5D7c")]:
            videos = self.client.get(f"/api/images/{image_id}/tutorials").json()["tutorials"]
            self.assertIn(expected, {item["id"] for item in videos})
            self.assertEqual(len(videos), len({item["id"] for item in videos}))
            self.assertTrue(all(item["match_type"] == "exact" for item in videos))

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
