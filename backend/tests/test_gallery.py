from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import database
from backend.main import app
from backend.recommendations.discovery import mix_gallery, personal_slot


class GalleryTests(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.enterContext(patch.object(database, "DB_PATH", Path(directory.name) / "gallery.sqlite3"))
        self.client = self.enterContext(TestClient(app))
        self.client.put("/api/style-interests", json={"styles": ["Sketching"]}).raise_for_status()

    def page(self, **params):
        response = self.client.get("/api/gallery", params=params)
        response.raise_for_status()
        return response.json()

    def test_depth_schedule_and_cold_start_fallback(self):
        ratios = (8, 6, 4, 2)
        self.assertEqual([sum(personal_slot(i, ratios) for i in range(start, start + 10))
                          for start in range(0, 50, 10)], [8, 6, 4, 2, 2])
        self.assertEqual(sum(personal_slot(i, (3,)) for i in range(10)), 3)
        images = [{"id": i, "subjects": ["forest" if i < 2 else "portrait"]} for i in range(3)]
        mixed = mix_gallery(images, {}, {1}, {"forest": 1}, (1,))
        self.assertEqual([image["id"] for image in mixed], [0, 2, 1])
        self.assertEqual(mix_gallery([], {}, set(), {}, ratios), [])

    def test_cursor_keeps_order_across_interactions_and_filters(self):
        initial = self.page(limit=30)
        self.assertIn("Sketching", initial["images"][0]["styles"])
        first = self.page(limit=10)
        self.assertEqual(first["images"], initial["images"][:10])
        target = initial["images"][11]["id"]
        self.client.put(f"/api/images/{target}/like").raise_for_status()
        next_page = self.page(cursor=first["next_cursor"])
        self.assertEqual([image["id"] for image in next_page["images"]],
                         [image["id"] for image in initial["images"][10:20]])
        self.assertTrue(next(image["liked"] for image in next_page["images"] if image["id"] == target))

        seen = {image["id"] for image in first["images"]}
        current = next_page
        while True:
            ids = {image["id"] for image in current["images"]}
            self.assertTrue(seen.isdisjoint(ids))
            seen.update(ids)
            if not current["next_cursor"]:
                break
            current = self.page(cursor=current["next_cursor"])
        self.assertEqual(len(seen), len(self.client.get("/api/images").json()))
        response = self.client.get("/api/gallery", params={"style": "Sketching", "cursor": first["next_cursor"]})
        self.assertEqual(response.status_code, 400)
        with patch("backend.routes.gallery.monotonic", return_value=10**12):
            self.assertEqual(self.client.get("/api/gallery", params={"cursor": first["next_cursor"]}).status_code, 410)

    def test_small_style_and_scoped_search(self):
        style = self.page(style="Sketching")
        self.assertIsNone(style["next_cursor"])
        self.assertTrue(all("Sketching" in image["styles"] for image in style["images"]))
        expected = self.client.get("/api/images", params={"style": "Sketching", "q": "mountains"}).json()
        first = self.page(style="Sketching", q="mountains", limit=1)
        second = self.page(style="Sketching", q="mountains", cursor=first["next_cursor"])
        self.assertEqual(first["images"] + second["images"], expected)
        self.assertIsNone(second["next_cursor"])
        self.assertEqual(len(self.page(style="Fashion", q="dresses")["images"]), 2)
        self.assertEqual(self.page(style="Fashion", q="mountains"), {"images": [], "next_cursor": None})
