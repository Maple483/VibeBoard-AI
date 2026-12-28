import base64
import json
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

import numpy as np
from fastapi.testclient import TestClient
from PIL import Image

from backend import database
from backend.image_ai.settings import EMBEDDING_DIM, MODEL_NAME, MODEL_REVISION, TAG_PROMPTS, TAG_SET_ID
from backend.main import app
from backend.recommendations.events import record_event
from backend.recommendations.training_consent import training_scope
from backend.two_tower.dataset import load_dataset
from backend.scripts.generate_embeddings import generate_embeddings
from backend.tests.test_upload_autofill import sample


class CommunityTests(TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.object(database, "DB_PATH", Path(folder) / "community.sqlite3"))
        self.client = self.enterContext(TestClient(app))

    @staticmethod
    def payload():
        exif = Image.Exif()
        exif[270] = "A private camera note"
        return {
            "metadata": {
                "title": "Blizzard above the ridge", "style": "Sketching", "subject": "mountain landscape",
                "medium": "Graphite pencil", "description": "Drawn from a winter hike.", "tags": ["ridgeline", "snow storm"],
                "artist": "Local artist", "license": "All rights reserved (display permission)", "sharing_confirmed": True,
            },
            "image_base64": base64.b64encode(sample("JPEG", exif=exif)).decode(),
            "mime": "image/jpeg",
            "ai_suggestions": {"title": "Cat (Cartoon)", "style": "Cartoon", "subject": "cat", "tags": ["cat"]},
        }

    def publish(self, ready=True):
        vector = np.eye(1, EMBEDDING_DIM, dtype=np.float32)[0]
        result = (vector, [("Mountain landscape", 0.8)]) if ready else None
        with patch("backend.artwork.community.encode_artwork", return_value=result):
            response = self.client.post("/api/community", json=self.payload())
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def test_publish_preserves_reviewed_metadata_and_strips_exif(self):
        published = self.publish()
        image_id = published["id"]
        self.assertLess(image_id, 2**53)
        self.assertEqual(published["embedding_status"], "ready")
        detail = self.client.get(f"/api/images/{image_id}").json()
        self.assertEqual(detail["title"], "Blizzard above the ridge")
        self.assertEqual(detail["styles"], ["Sketching"])
        self.assertEqual(detail["description"], "Drawn from a winter hike.")
        self.assertTrue(detail["embedding_ready"])
        self.assertNotIn("ai_suggestions", detail)
        file = self.client.get(detail["url"])
        self.assertEqual(file.status_code, 200)
        self.assertEqual(file.headers["x-content-type-options"], "nosniff")
        with Image.open(BytesIO(file.content)) as image:
            self.assertFalse(image.getexif())
        self.assertIn(self.client.get("/api/community/media/../vibeboard.sqlite3").status_code, (404, 405))
        with database.database() as db:
            row = db.execute("SELECT * FROM community_artworks WHERE image_id=?", (image_id,)).fetchone()
            self.assertEqual(row["owner_id"], database.DEMO_USER)
            self.assertEqual(row["subject"], "mountain landscape")
            self.assertTrue(row["published_at"])
            self.assertEqual(json.loads(row["ai_suggestions"])["subject"], "cat")
        for query in ("blizzard", "mountains", "snow storm"):
            result = self.client.get("/api/gallery", params={"style": "Sketching", "q": query}).json()["images"]
            self.assertIn(image_id, [item["id"] for item in result])
        self.assertIn(image_id, [item["id"] for item in self.client.get("/api/recommendations?limit=100").json()])
        self.assertTrue(self.client.put(f"/api/images/{image_id}/like").json()["liked"])
        board = self.client.post("/api/moodboards", json={"name": "Winter studies"}).json()["id"]
        self.assertTrue(self.client.put(f"/api/moodboards/{board}/images/{image_id}").json()["saved"])
        self.assertTrue(self.client.get(f"/api/images/{image_id}/tutorials").json()["tutorials"])

    def test_pending_upload_is_visible_and_can_be_backfilled(self):
        image_id = self.publish(ready=False)["id"]
        self.assertFalse(self.client.get(f"/api/images/{image_id}").json()["embedding_ready"])
        self.assertNotIn(image_id, [item["id"] for item in self.client.get("/api/recommendations?limit=100").json()])
        encoder = Mock()
        encoder.encode_image.return_value = np.eye(1, EMBEDDING_DIM, dtype=np.float32)[0]
        encoder.tag_vectors = np.stack([encoder.encode_image.return_value] * len(TAG_PROMPTS))
        result = generate_embeddings(encoder_factory=lambda: encoder, community_only=True)
        self.assertEqual(result["updated"], 1)
        self.assertTrue(self.client.get(f"/api/images/{image_id}").json()["embedding_ready"])
        self.assertIn(image_id, [item["id"] for item in self.client.get("/api/recommendations?limit=100").json()])

    def test_validation_rolls_back_publication(self):
        data = self.payload()
        data["metadata"]["sharing_confirmed"] = False
        self.assertEqual(self.client.post("/api/community", json=data).status_code, 422)
        data["metadata"]["sharing_confirmed"] = True
        data["image_base64"] = "////"
        self.assertEqual(self.client.post("/api/community", json=data).status_code, 415)
        data["image_base64"] = "bad$"
        self.assertEqual(self.client.post("/api/community", json=data).status_code, 422)
        with database.database() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM community_artworks").fetchone()[0], 0)

    def test_owners_manage_own_uploads_without_removing_boards(self):
        image_id = self.publish()["id"]
        metadata = self.payload()["metadata"]
        metadata["title"] = "Revised artwork"
        metadata["subject"] = "cat"
        metadata["style"] = "Cartoon"
        self.client.patch(f"/api/community/{image_id}", json=metadata).raise_for_status()
        self.assertEqual(self.client.get("/api/community/mine").json()["artworks"][0]["title"], "Revised artwork")
        detail = self.client.get(f"/api/images/{image_id}").json()
        self.assertEqual(detail["styles"], ["Cartoon"])
        self.assertTrue(detail["embedding_ready"])
        self.assertEqual(self.client.patch("/api/community/850001001", json=metadata).status_code, 404)

        with database.database() as db:
            db.execute("INSERT INTO users (id, name) VALUES (2, 'Second local profile')")
            db.execute("UPDATE community_artworks SET owner_id=2 WHERE image_id=?", (image_id,))
        self.assertEqual(self.client.get("/api/community/mine").json()["artworks"], [])
        self.assertEqual(self.client.patch(f"/api/community/{image_id}", json=metadata).status_code, 404)
        self.assertEqual(self.client.delete(f"/api/community/{image_id}").status_code, 404)
        with database.database() as db:
            db.execute("UPDATE community_artworks SET owner_id=1 WHERE image_id=?", (image_id,))
        self.client.put(f"/api/images/{image_id}/like").raise_for_status()
        board = self.client.post("/api/moodboards", json={"name": "Keep this board"}).json()["id"]
        self.client.put(f"/api/moodboards/{board}/images/{image_id}").raise_for_status()
        self.assertEqual(self.client.delete(f"/api/community/{image_id}").status_code, 204)
        self.assertEqual(self.client.get(detail["url"]).status_code, 404)
        self.assertEqual(self.client.get(f"/api/images/{image_id}").status_code, 404)
        self.assertEqual(self.client.get(f"/api/moodboards/{board}").json()["images"], [])

    def test_training_requires_independent_artwork_and_interaction_opt_ins(self):
        opted_in = self.publish()["id"]
        opted_out = self.publish()["id"]
        metadata = self.payload()["metadata"] | {"allow_training": True}
        self.client.patch(f"/api/community/{opted_in}", json=metadata).raise_for_status()
        self.client.put(f"/api/images/{opted_in}/like").raise_for_status()
        self.client.put(f"/api/images/{opted_out}/like").raise_for_status()
        with database.database() as db:
            db.execute("INSERT INTO users (id, name) VALUES (2, 'Nonconsenting local profile')")
            record_event(db, 2, opted_in, "save")
            eligible, users = training_scope(db)
            self.assertIn(opted_in, eligible)
            self.assertNotIn(opted_out, eligible)
            self.assertNotIn(1366919, eligible)
            self.assertEqual(users, ())
            vector = np.eye(1, EMBEDDING_DIM, dtype="<f4")[0].tobytes()
            for image_id in sorted(eligible - {opted_in})[:12]:
                db.execute("INSERT INTO image_embeddings VALUES (?, ?, ?, 'fixture', ?, ?)",
                           (image_id, MODEL_NAME, MODEL_REVISION, TAG_SET_ID, vector))
        with self.assertRaisesRegex(ValueError, "No eligible recorded interactions"):
            load_dataset("stored", 42, 2)
        self.client.put("/api/community/interaction-training", json={"allowed": True}).raise_for_status()
        dataset = load_dataset("stored", 42, 2)
        self.assertEqual(dataset.consenting_users, (database.DEMO_USER,))
        self.assertEqual([(event.image_id, event.kind) for events, _ in dataset.histories for event in events],
                         [(opted_in, "like")])
        self.assertNotIn(opted_out, load_dataset("simulated", 42, 2).embeddings)
        self.client.patch(f"/api/community/{opted_in}", json=metadata | {"allow_training": False}).raise_for_status()
        self.assertNotIn(opted_in, load_dataset("simulated", 42, 2).embeddings)
        self.client.put("/api/community/interaction-training", json={"allowed": False}).raise_for_status()
        self.assertFalse(self.client.get("/api/community/mine").json()["interaction_training"])
