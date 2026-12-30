import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import numpy as np
from fastapi.testclient import TestClient
from PIL import Image

from backend import database, seed
from backend.image_ai.settings import EMBEDDING_DIM, MODEL_NAME, MODEL_REVISION, TAG_PROMPTS, TAG_SET_ID
from backend.image_ai.vectors import decode_vector, normalize_vectors
from backend.main import app
from backend.scripts.generate_embeddings import generate_embeddings


def vector(*values):
    result = np.zeros(EMBEDDING_DIM, dtype=np.float32)
    result[:len(values)] = values
    return result


class ImageAITests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        path_patch = patch.object(database, "DB_PATH", self.root / "test.sqlite3")
        path_patch.start()
        self.addCleanup(path_patch.stop)

    def test_generation_and_invalidation(self):
        with patch.object(database, "seed_images"):
            database.initialize()
            with database.database() as db:
                db.execute("""
                    INSERT INTO images (id, title, category, url, attribution, source_url, shape, position, medium)
                    VALUES (1, 'Sample', 'Nature', '/sample.png', 'Artist', 'https://example.org', 0, 0, 'Watercolor')
                """)
            source = self.root / "sample.png"
            Image.new("RGBA", (8, 8), "red").save(source)

            encoder = Mock()
            encoder.encode_image.return_value = vector(3, 4)
            encoder.tag_vectors = np.stack([vector(1) for _ in TAG_PROMPTS])
            factory = Mock(return_value=encoder)
            self.assertEqual(generate_embeddings(self.root, factory), {"updated": 1, "skipped": 0, "failed": 0})
            self.assertEqual(encoder.encode_image.call_args.args[0].mode, "RGB")
            with database.database() as db:
                record = db.execute("SELECT * FROM image_embeddings").fetchone()
                result = decode_vector(record["vector"])
                self.assertEqual(result.shape, (512,))
                self.assertAlmostEqual(float(np.linalg.norm(result)), 1.0)
                self.assertEqual(record["model_name"], MODEL_NAME)
                self.assertEqual(record["model_revision"], MODEL_REVISION)
                self.assertEqual(record["tag_set_id"], TAG_SET_ID)
                tags = db.execute("SELECT * FROM image_ai_tags").fetchall()
                self.assertEqual(len(tags), 4)
                self.assertIn(tags[0]["tag"], dict(TAG_PROMPTS))
                self.assertAlmostEqual(tags[0]["score"], 0.6)

            factory.reset_mock()
            self.assertEqual(generate_embeddings(self.root, factory)["skipped"], 1)
            factory.assert_not_called()
            with database.database() as db:
                db.execute("UPDATE image_embeddings SET tag_set_id = 'previous'")
            self.assertEqual(generate_embeddings(self.root, factory)["updated"], 1)
            Image.new("RGB", (8, 8), "blue").save(source)
            self.assertEqual(generate_embeddings(self.root, factory)["updated"], 1)
            with database.database() as db:
                changed = db.execute("SELECT image_fingerprint FROM image_embeddings").fetchone()[0]
            self.assertNotEqual(changed, record["image_fingerprint"])
            source.unlink()
            with self.assertLogs("backend.scripts.generate_embeddings", level="WARNING"):
                self.assertEqual(generate_embeddings(self.root, factory)["failed"], 1)

    def test_similarity_ranking_and_missing_embeddings(self):
        with TestClient(app) as client:
            ids = [item["id"] for item in client.get("/api/images").json()]
            query, closest, second, opposite, outdated, missing = ids[:6]
            url = f"/api/images/{query}"
            self.assertEqual(client.get(url + "/similar").json(), [])
            self.assertFalse(client.get(url).json()["embedding_ready"])
            self.assertEqual(client.get(url).json()["ai_tags"], [])

            with database.database() as db:
                db.executemany("""
                    INSERT INTO image_embeddings VALUES (?, ?, ?, 'fake', ?, ?)
                """, [(image_id, MODEL_NAME, revision, TAG_SET_ID, normalize_vectors(values).tobytes())
                      for image_id, revision, values in (
                          (query, MODEL_REVISION, vector(1)),
                          (closest, MODEL_REVISION, vector(4, 1)),
                          (second, MODEL_REVISION, vector(1, 1)),
                          (opposite, MODEL_REVISION, vector(-1)),
                          (outdated, "old revision", vector(1)),
                      )])
                db.execute("INSERT INTO image_ai_tags VALUES (?, 'Mountain landscape', 0.8)", (query,))

            detail = client.get(url).json()
            self.assertTrue(detail["embedding_ready"])
            self.assertEqual(detail["ai_tags"], [{"tag": "Mountain landscape", "score": 0.8}])
            self.assertEqual(detail["medium"], "Photography")
            results = client.get(url + "/similar").json()
            self.assertEqual([item["id"] for item in results], [closest, second, opposite])
            self.assertGreater(results[0]["similarity"], results[1]["similarity"])
            self.assertAlmostEqual(results[-1]["similarity"], -1)
            self.assertEqual(client.get(url + "/similar?limit=1").json(), results[:1])
            self.assertEqual(client.get(url + "/similar?limit=0").status_code, 422)
            self.assertEqual(client.get(f"/api/images/{missing}/similar").json(), [])
            self.assertEqual(client.get("/api/images/1").status_code, 404)
            self.assertEqual(client.get("/api/images/1/similar").status_code, 404)
            self.assertEqual(client.get("/api/images/99999999999999999999/similar").status_code, 422)

    def test_artwork_catalog_keeps_artist_credit_and_medium(self):
        (self.root / "gallery.json").write_text(json.dumps([{
            "id": 90000001, "title": "Study in Blue", "category": "Nature",
            "url": "/art/study.png", "attribution": "Example artist, CC BY 4.0",
            "source_url": "https://example.org/study", "medium": "Watercolor",
        }]), encoding="utf-8")
        with patch.object(seed, "Path", return_value=self.root / "seed.py"):
            with TestClient(app) as client:
                results = client.get("/api/images?q=watercolor").json()
                self.assertEqual([image["title"] for image in results], ["Study in Blue"])
                detail = client.get("/api/images/90000001").json()
                self.assertEqual(detail["medium"], "Watercolor")
                self.assertEqual(detail["attribution"], "Example artist, CC BY 4.0")
                self.assertEqual(detail["source_url"], "https://example.org/study")
                self.assertEqual(detail["category"], "Nature")

    def test_phase_one_database_is_migrated_in_place(self):
        with database.database() as db:
            db.executescript("""
                CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT NOT NULL, onboarded INTEGER NOT NULL);
                CREATE TABLE images (
                    id INTEGER PRIMARY KEY, title TEXT NOT NULL, category TEXT NOT NULL, url TEXT NOT NULL,
                    attribution TEXT NOT NULL, source_url TEXT NOT NULL, shape INTEGER NOT NULL, position INTEGER NOT NULL
                );
                CREATE TABLE likes (user_id INTEGER REFERENCES users(id), image_id INTEGER REFERENCES images(id),
                    PRIMARY KEY (user_id, image_id));
                CREATE TABLE interests (user_id INTEGER REFERENCES users(id), category TEXT NOT NULL,
                    PRIMARY KEY (user_id, category));
                CREATE TABLE moodboards (id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id), name TEXT NOT NULL);
                CREATE TABLE moodboard_images (moodboard_id INTEGER REFERENCES moodboards(id),
                    image_id INTEGER REFERENCES images(id), PRIMARY KEY (moodboard_id, image_id));
                INSERT INTO users VALUES (1, 'Demo', 1);
                INSERT INTO images VALUES (775201, 'The forest boardwalk', 'Nature', '/photos/775201.jpg',
                    'Pexels', 'https://www.pexels.com/photo/775201/', 0, 0);
                INSERT INTO likes VALUES (1, 775201);
                INSERT INTO interests VALUES (1, 'Nature');
                INSERT INTO moodboards VALUES (7, 1, 'References');
                INSERT INTO moodboard_images VALUES (7, 775201);
            """)

        with TestClient(app) as client:
            self.assertTrue(client.get("/api/interests").json()["onboarded"])
            self.assertEqual(client.get("/api/interests").json()["selected"], ["Nature"])
            results = client.get("/api/images?personalized=true&q=FOREST").json()
            self.assertTrue(results[0]["liked"])
            self.assertEqual(results[0]["medium"], "Photography")
            self.assertEqual(client.get("/api/moodboards/7").json()["images"][0]["id"], 775201)
            self.assertFalse(client.delete("/api/images/775201/like").json()["liked"])
            self.assertTrue(client.put("/api/images/775201/like").json()["liked"])
            self.assertTrue(client.put("/api/moodboards/7/images/775201").json()["saved"])
            self.assertEqual(len(client.get("/api/moodboards/7").json()["images"]), 1)
            self.assertFalse(client.delete("/api/moodboards/7/images/775201").json()["saved"])
            self.assertEqual(client.get("/api/moodboards/7").json()["images"], [])
            cookies = client.cookies
        with TestClient(app, cookies=cookies) as client:
            self.assertTrue(client.get("/api/images/775201").json()["liked"])
            self.assertEqual(client.get("/api/moodboards/7").json()["name"], "References")


if __name__ == "__main__":
    unittest.main()
