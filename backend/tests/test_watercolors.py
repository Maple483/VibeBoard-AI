import json
from base64 import b64encode
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import numpy as np
from fastapi.testclient import TestClient
from PIL import Image

from backend import database
from backend.artwork.watercolors import import_watercolors, met_watercolor, review_summary
from backend.image_ai.settings import EMBEDDING_DIM, TAG_PROMPTS
from backend.main import app
from backend.scripts.generate_embeddings import generate_embeddings


def met_record(index, **overrides):
    return {
        "objectID": index, "isPublicDomain": True, "title": f"River painting {index}",
        "medium": "Watercolor over graphite on paper", "classification": "Drawings",
        "artistDisplayName": "Museum artist", "tags": [{"term": "Rivers"}, {"term": "Bridges"}],
        "primaryImageSmall": f"https://images.metmuseum.org/CRDImages/test/{index}.jpg",
        **overrides,
    }


class FixtureMuseum:
    def __init__(self):
        self.reads = []

    def json(self, url, **params):
        index = int(url.rsplit("/", 1)[-1])
        return {
            10: met_record(10, medium="Oil on canvas with watercolor effects"),
            11: met_record(11, isPublicDomain=False),
            12: met_record(12),
            13: met_record(13),
            14: met_record(14),
        }[index]

    def read(self, url, max_bytes):
        self.reads.append(url)
        if url.startswith("https://datasets-server."):
            params = parse_qs(urlparse(url).query)
            assert params["dataset"] == ["jaddai/openbrush"]
            return json.dumps({"rows": [{"row_idx": 0, "row": {
                "id": "000010_1234abcd", "artist": "Museum artist",
                "tags": ["oil_painting", "watercolor_effects"], "style_description": "Oil with watercolor effects",
            }}]}).encode()
        colour = (2, 60, 121) if url.endswith("14.jpg") else (4, 108, 77)
        with BytesIO() as buffer:
            Image.new("RGB", (80, 100), colour).save(buffer, format="JPEG")
            return buffer.getvalue()


class Encoder:
    def __init__(self):
        self.vector = np.zeros(EMBEDDING_DIM, dtype="float32")
        self.vector[0] = 1
        self.tag_vectors = np.tile(self.vector, (len(TAG_PROMPTS), 1))

    def encode_image(self, _image):
        return self.vector


class WatercolorTests(TestCase):
    def setUp(self):
        temp = self.enterContext(TemporaryDirectory())
        self.temp = Path(temp)
        self.public = self.temp / "public"
        self.enterContext(patch.object(database, "DB_PATH", Path(temp) / "test.sqlite3"))
        self.enterContext(patch("backend.artwork.watercolors.met_ids", side_effect=lambda *_: iter((10, 11, 12, 13, 14))))
        self.source = FixtureMuseum()

    def test_licenses_and_medium_verification(self):
        self.assertIsNone(met_watercolor(met_record(1, isPublicDomain=False)))
        self.assertIsNone(met_watercolor(met_record(1, medium="Watercolor and oil on canvas")))
        self.assertIsNone(met_watercolor(met_record(1, medium="Watercolor", classification="Prints")))
        self.assertIsNone(met_watercolor(met_record(1, medium="Watercolor on paper", objectName="Birth certificate")))
        self.assertIsNone(met_watercolor(met_record(1, primaryImageSmall="https://example.com/asset.jpg")))
        self.assertEqual(met_watercolor(met_record(1, medium="Watercolour on paper")).license, "CC0 1.0")

    def test_verified_batch_deduplicates_resumes_and_integrates(self):
        self.assertEqual(import_watercolors(2, public_dir=self.public, client=self.source), {"openbrush": 0, "met": 2})
        self.assertEqual(review_summary(), {"met": 3, "openbrush": 1})
        first_reads = len(self.source.reads)
        self.assertEqual(import_watercolors(2, public_dir=self.public, client=self.source), {"openbrush": 0, "met": 2})
        self.assertEqual(len(self.source.reads), first_reads)
        with database.database() as db:
            rows = db.execute("""
                SELECT i.id, i.title, i.source_url, i.url, i.artist, i.license, i.styles FROM images i
                JOIN watercolor_batch w ON w.image_id=i.id ORDER BY i.id
            """).fetchall()
        self.assertEqual([row["title"] for row in rows], ["River painting 12", "River painting 14"])
        self.assertEqual(rows[0]["styles"], '["Watercolor"]')
        self.assertEqual(rows[0]["artist"], "Museum artist")
        self.assertEqual(rows[0]["license"], "CC0 1.0")
        self.assertTrue(rows[0]["source_url"].endswith("/12"))
        first_file = self.public / rows[0]["url"].lstrip("/")
        first_file.unlink()
        self.assertEqual(import_watercolors(2, public_dir=self.public, client=self.source), {"openbrush": 0, "met": 2})
        self.assertTrue(first_file.is_file())
        self.assertEqual(generate_embeddings(public_dir=self.public, encoder_factory=Encoder, watercolor_only=True)["updated"], 2)
        self.assertEqual(generate_embeddings(public_dir=self.public, encoder_factory=Encoder, watercolor_only=True)["skipped"], 2)

        with TestClient(app) as client:
            hits = client.get("/api/images", params={"style": "Watercolor", "q": "Bridges"}).json()
            self.assertEqual({hit["id"] for hit in hits}, {row["id"] for row in rows})
            self.assertEqual(client.get(f"/api/images/{rows[0]['id']}/similar").json()[0]["id"], rows[1]["id"])
            self.assertTrue(client.put(f"/api/images/{rows[0]['id']}/like").json()["liked"])
            board = client.post("/api/moodboards", json={"name": "Rivers"}).json()["id"]
            client.put(f"/api/moodboards/{board}/images/{rows[0]['id']}").raise_for_status()
            self.assertEqual(client.get(f"/api/moodboards/{board}").json()["images"][0]["id"], rows[0]["id"])

    def test_openbrush_requires_independent_object_metadata(self):
        path = self.temp / "review.json"
        path.write_text(json.dumps([{"row_index": 5, "openbrush_id": "000010_1234abcd", "met_object_id": 12}]))
        native = self.source.read
        picture = b64encode(native("https://images.metmuseum.org/CRDImages/test/12.jpg", 1_000_000)).decode()

        def browser_data(url, max_bytes):
            if url.startswith("https://datasets-server."):
                return json.dumps({"rows": [{"row_idx": 5, "row": {
                    "id": "000010_1234abcd", "artist": "Museum artist", "tags": ["watercolor"],
                    "image": {"bytes": picture},
                }}]}).encode()
            return native(url, max_bytes)

        with patch.object(self.source, "read", side_effect=browser_data):
            result = import_watercolors(1, openbrush_review=path, public_dir=self.public, client=self.source)
        self.assertEqual(result, {"openbrush": 1, "met": 0})
        with database.database() as db:
            source = db.execute("""
                SELECT source_id, source_url, attribution FROM artwork_imports a
                JOIN images i ON i.id=a.image_id WHERE a.source='openbrush'
            """).fetchone()
        self.assertEqual(source["source_id"], "000010_1234abcd")
        self.assertTrue(source["source_url"].endswith("/12"))
        self.assertIn("OpenBrush", source["attribution"])
