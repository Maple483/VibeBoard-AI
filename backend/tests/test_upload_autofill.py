from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

import numpy as np
from fastapi.testclient import TestClient
from PIL import Image

from backend import database
from backend.artwork.metadata import ART_STYLES, SUBJECTS
from backend.artwork.uploads import MEDIA
from backend.image_ai.settings import EMBEDDING_DIM
from backend.main import app


def sample(fmt="PNG", size=(80, 64), exif=None):
    stream = BytesIO()
    options = {"exif": exif} if exif else {}
    Image.new("RGB", size, "orange").save(stream, format=fmt, **options)
    return stream.getvalue()


class AutofillTests(TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.object(database, "DB_PATH", Path(folder) / "upload.sqlite3"))
        self.client = self.enterContext(TestClient(app))

    def post(self, data, mime="image/png"):
        return self.client.post("/api/community/suggestions", content=data, headers={"content-type": mime})

    def test_supported_files_and_clip_confidence(self):
        model = Mock()
        vector = np.eye(1, EMBEDDING_DIM, dtype=np.float32)[0]
        text = np.zeros((len(ART_STYLES) + len(SUBJECTS) + len(MEDIA), EMBEDDING_DIM), dtype=np.float32)
        text[tuple(ART_STYLES).index("Cartoon"), 0] = .42
        text[len(ART_STYLES), 0] = .32
        text[-2, 0], text[-1, 0] = .28, .29
        model.encode_image.return_value = vector
        model.encode_text.return_value = text
        with patch("backend.artwork.uploads.local_encoder", return_value=model):
            for fmt, mime in (("JPEG", "image/jpeg"), ("PNG", "image/png"), ("WEBP", "image/webp")):
                response = self.post(sample(fmt), mime)
                response.raise_for_status()
                result = response.json()
                self.assertEqual(result["style"], "Cartoon")
                self.assertEqual(result["subject"], "cat")
                self.assertEqual(result["title"], "Cat (Cartoon)")
                self.assertEqual(result["medium"], "")
                self.assertIn("cat", result["tags"])

    def test_reject_content_format_size_and_dimensions(self):
        self.assertEqual(self.post(b"not an image").status_code, 415)
        self.assertEqual(self.post(sample(), "image/jpeg").status_code, 415)
        self.assertEqual(self.post(sample(), "image/gif").status_code, 415)
        self.assertEqual(self.post(sample(size=(1, 80))).status_code, 413)
        self.assertEqual(self.post(b" " * (8 * 1024 * 1024 + 1)).status_code, 413)

    def test_missing_model_allows_client_to_continue_manually(self):
        with patch("backend.artwork.uploads.local_encoder", side_effect=OSError):
            result = self.post(sample())
            self.assertEqual(result.status_code, 503)
            self.assertIn("yourself", result.json()["detail"])
