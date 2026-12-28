from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import numpy as np
from fastapi.testclient import TestClient
from PIL import Image

from backend import database
from backend.image_ai.settings import EMBEDDING_DIM, MODEL_NAME, MODEL_REVISION, TAG_SET_ID
from backend.main import app

REFERENCE = 850001001
SAME = 850001002
OTHER = 850001007
DUPLICATE = 850001008


def vector(a=1, b=0):
    values = np.zeros(EMBEDDING_DIM, dtype="<f4")
    values[:2] = a, b
    return values


def image_bytes(format="PNG", size=(80, 64), color="red"):
    output = BytesIO()
    Image.new("RGB", size, color).save(output, format=format)
    return output.getvalue()


class VisualSearchTests(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.enterContext(patch.object(database, "DB_PATH", Path(directory.name) / "visual.sqlite3"))
        self.client = self.enterContext(TestClient(app))

    def records(self):
        items = [(REFERENCE, "reference", vector()), (SAME, "same", vector(0.6, 0.8)),
                 (OTHER, "duplicate", vector()), (DUPLICATE, "duplicate", vector())]
        with database.database() as db:
            db.executemany("INSERT INTO image_embeddings VALUES (?, ?, ?, ?, ?, ?)", [
                (image_id, MODEL_NAME, MODEL_REVISION, fingerprint, TAG_SET_ID, embedding.tobytes())
                for image_id, fingerprint, embedding in items
            ])

    def upload(self, data, mime="image/png", **params):
        return self.client.post("/api/visual-search/upload", params=params, content=data,
                                headers={"content-type": mime})

    def test_catalog_groups_by_style_and_deduplicates(self):
        self.records()
        with patch("backend.image_ai.visual.local_encoder") as encoder:
            response = self.client.get(f"/api/visual-search/images/{REFERENCE}")
        response.raise_for_status()
        result = response.json()
        self.assertEqual(result["reference_styles"], ["Cartoon"])
        self.assertEqual([item["id"] for item in result["same_style"]], [SAME])
        self.assertEqual([item["id"] for item in result["other_styles"]], [OTHER])
        self.assertLess(result["same_style"][0]["similarity"], result["other_styles"][0]["similarity"])
        encoder.assert_not_called()

    def test_region_crops_local_preview_and_checks_bounds(self):
        self.records()
        path = f"/api/visual-search/images/{REFERENCE}/region"
        with patch("backend.routes.visual_search.read_preview", return_value=image_bytes()), patch(
            "backend.image_ai.visual.local_encoder"
        ) as factory:
            def encode(image):
                self.assertEqual(image.size, (40, 32))
                return vector()
            factory.return_value.encode_image.side_effect = encode
            response = self.client.post(path, json={"x": 0.25, "y": 0.25, "width": 0.5, "height": 0.5})
            response.raise_for_status()
            self.assertEqual(response.json()["same_style"][0]["id"], SAME)
            self.assertEqual(self.client.post(path, json={"x": .9, "y": 0, "width": .5, "height": 1}).status_code, 422)
            self.assertEqual(self.client.post(path, json={"x": 0, "y": 0, "width": .01, "height": .01}).status_code, 422)

    def test_upload_detects_style_and_allows_an_override(self):
        self.records()
        with patch("backend.image_ai.visual.local_encoder") as factory:
            model = factory.return_value
            model.encode_image.return_value = vector()
            model.encode_text.return_value = np.stack([vector()] + [vector(0, 1)] * 6)
            for format, mime in (("PNG", "image/png"), ("JPEG", "image/jpeg"), ("WEBP", "image/webp")):
                response = self.upload(image_bytes(format), mime)
                response.raise_for_status()
                self.assertEqual(response.json()["suggested_style"], "Cartoon")
            self.assertEqual(len(self.upload(image_bytes(), style="Line Art").json()["same_style"]), 1)
            self.assertEqual(self.upload(image_bytes(), style="").json()["reference_styles"], [])
            model.encode_text.return_value = np.stack([vector()] * 7)
            self.assertIsNone(self.upload(image_bytes()).json()["suggested_style"])
        with database.database() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM image_embeddings").fetchone()[0], 4)

    def test_invalid_uploads_and_missing_embeddings(self):
        self.assertEqual(self.upload(b"not an image").status_code, 415)
        self.assertEqual(self.upload(image_bytes(), "image/jpeg").status_code, 415)
        self.assertEqual(self.upload(image_bytes(), "application/octet-stream").status_code, 415)
        self.assertEqual(self.upload(image_bytes(size=(1, 64))).status_code, 413)
        self.assertEqual(self.upload(b"x" * (8 * 1024 * 1024 + 1)).status_code, 413)
        self.assertFalse(self.upload(image_bytes()).json()["catalog_ready"])
        self.assertFalse(self.client.get(f"/api/visual-search/images/{REFERENCE}").json()["catalog_ready"])
        self.records()
        with database.database() as db:
            db.execute("DELETE FROM image_embeddings WHERE image_id = ?", (REFERENCE,))
        with patch("backend.image_ai.visual.local_encoder", side_effect=ImportError):
            self.assertEqual(self.client.get(f"/api/visual-search/images/{REFERENCE}").status_code, 503)
        with patch("backend.image_ai.visual.local_encoder") as factory:
            factory.return_value.encode_image.return_value = vector()
            response = self.client.get(f"/api/visual-search/images/{REFERENCE}")
            self.assertEqual(response.json()["same_style"][0]["id"], SAME)
