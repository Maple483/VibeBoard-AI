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
COPY = 850001008
REGION = {"left": .25, "top": .25, "right": .75, "bottom": .75}


def reference_bytes():
    image = Image.new("RGB", (96, 80), "red")
    image.paste("green", (24, 20, 72, 60))
    result = BytesIO()
    image.save(result, "PNG")
    return result.getvalue()


class RegionSearchTests(TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.object(database, "DB_PATH", Path(directory) / "region.sqlite3"))
        self.client = self.enterContext(TestClient(app))
        self.enterContext(patch("backend.image_ai.regions.local_artwork_bytes", return_value=reference_bytes()))
        self.path = f"/api/images/{REFERENCE}/similar-region"
        self.query = np.eye(1, EMBEDDING_DIM, dtype="<f4")[0]

    def embeddings(self):
        with database.database() as db:
            for artwork, digest, pair in [
                (REFERENCE, "reference", (1, 0)), (SAME, "same", (.6, .8)),
                (OTHER, "other", (1, 0)), (COPY, "other", (1, 0)),
            ]:
                vector = np.zeros(EMBEDDING_DIM, dtype="<f4")
                vector[:2] = pair
                db.execute("INSERT INTO image_embeddings VALUES (?, ?, ?, ?, ?, ?)",
                           (artwork, MODEL_NAME, MODEL_REVISION, digest, TAG_SET_ID, vector.tobytes()))

    def test_crop_pixel_bounds_style_priority_and_duplicates(self):
        self.embeddings()
        def encode(crop):
            self.assertEqual(crop.size, (48, 40))
            self.assertEqual(crop.getextrema(), ((0, 0), (128, 128), (0, 0)))
            return self.query
        with patch("backend.routes.image_ai.encode_region", side_effect=encode):
            result = self.client.post(self.path, json=REGION)
        self.assertEqual(result.status_code, 200)
        same, other = (result.json()[key] for key in ("same_style", "other_styles"))
        self.assertEqual([item["id"] for item in same], [SAME])
        self.assertEqual([item["id"] for item in other], [OTHER])
        self.assertLess(same[0]["similarity"], other[0]["similarity"])

    def test_empty_catalog_invalid_region_and_missing_model(self):
        self.assertEqual(self.client.post(self.path, json=REGION).json(), {"same_style": [], "other_styles": []})
        self.assertEqual(self.client.post(self.path, json=REGION | {"left": .8}).status_code, 422)
        self.assertEqual(self.client.post(self.path, json=REGION | {"right": .26}).status_code, 422)
        self.embeddings()
        with patch("backend.image_ai.regions.local_encoder", side_effect=OSError):
            self.assertEqual(self.client.post(self.path, json=REGION).status_code, 503)

    def test_community_source_uses_the_stored_image(self):
        self.embeddings()
        with database.database() as db:
            db.execute("""
                INSERT INTO community_artworks (image_id, owner_id, storage_key, image_bytes, subject,
                    description, published_at, sharing_confirmed, embedding_status)
                VALUES (?, 1, ?, ?, 'cat', '', '2026-01-01', 1, 'ready')
            """, (REFERENCE, "fixture", reference_bytes()))
        with patch("backend.image_ai.regions.local_artwork_bytes") as local, patch(
            "backend.routes.image_ai.encode_region", return_value=self.query
        ):
            response = self.client.post(self.path, json=REGION)
        self.assertEqual(response.status_code, 200)
        local.assert_not_called()
