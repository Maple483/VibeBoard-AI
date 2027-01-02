from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import database
from backend.artwork.metadata import DISCOVERY_STYLES
from backend.main import app
from backend.routes.gallery import unique_artworks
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
        with database.database() as db:
            db.executemany("""
                INSERT INTO images (title, category, url, attribution, source_url, shape, position, styles)
                VALUES (?, 'Fine Art', ?, '', '', 0, ?, '["Sketching"]')
            """, [(f"Sketch {i}", f"/test/{i}.jpg", 1000 + i) for i in range(35)])
        initial = self.page(limit=30, style="Sketching")
        self.assertIn("Sketching", initial["images"][0]["styles"])
        first = self.page(limit=10, style="Sketching")
        self.assertEqual(first["images"], initial["images"][:10])
        target = initial["images"][11]["id"]
        self.client.put(f"/api/images/{target}/like").raise_for_status()
        next_page = self.page(style="Sketching", cursor=first["next_cursor"])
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
            current = self.page(style="Sketching", cursor=current["next_cursor"])
        self.assertEqual(len(seen), len(self.client.get("/api/images?style=Sketching").json()))
        response = self.client.get("/api/gallery", params={"style": "Cartoon", "cursor": first["next_cursor"]})
        self.assertEqual(response.status_code, 400)
        with patch("backend.routes.gallery.monotonic", return_value=10**12):
            self.assertEqual(self.client.get("/api/gallery", params={"style": "Sketching", "cursor": first["next_cursor"]}).status_code, 410)

    def test_all_is_one_finite_union_of_homepage_styles(self):
        with database.database() as db:
            db.execute(
                "UPDATE images SET styles = ? WHERE id = 850001001",
                ('["Cartoon", "Sketching"]',),
            )
        supported = set(DISCOVERY_STYLES)
        catalog = self.client.get("/api/images").json()
        expected = {image["id"] for image in catalog if supported.intersection(image["styles"])}
        all_artwork = self.page(style="All", limit=1)
        self.assertIsNone(all_artwork["next_cursor"])
        actual = [image["id"] for image in all_artwork["images"]]
        self.assertEqual(set(actual), expected)
        self.assertEqual(len(actual), len(expected))
        self.assertNotIn(1366919, actual)
        searched = self.page(q="mountains")
        self.assertIsNone(searched["next_cursor"])
        searched_ids = {image["id"] for image in searched["images"]}
        self.assertTrue({850000003, 850001003, 850001004} <= searched_ids)
        self.assertNotIn(1366919, searched_ids)

    def test_all_hides_asset_copies_and_mislabeled_photos(self):
        with database.database() as db:
            db.execute("""
                INSERT INTO images (id, title, category, url, attribution, source_url,
                                    shape, position, medium, styles)
                SELECT 999100001, title, category, url, attribution, source_url,
                       shape, position + 1, medium, '["Line Art"]'
                FROM images WHERE id = 850001001
            """)
            db.execute("UPDATE images SET styles = '[\"Sketching\"]' WHERE id = 1366919")
        all_artwork = self.page()
        self.assertIsNone(all_artwork["next_cursor"])
        ids = {image["id"] for image in all_artwork["images"]}
        self.assertEqual(len(ids & {850001001, 999100001}), 1)
        self.assertNotIn(1366919, ids)
        self.assertIn(999100001, {image["id"] for image in self.page(style="Line Art")["images"]})

    def test_all_deduplicates_linked_fingerprints_and_aliases_in_order(self):
        images = [
            {"id": 1, "url": "/first.jpg", "original_url": "https://example.com/a.jpg"},
            {"id": 2, "url": "/second.jpg", "original_url": "https://example.com/b.jpg"},
            {"id": 3, "url": "/other.jpg", "original_url": "https://example.com/a.jpg"},
            {"id": 4, "url": "/unrelated.jpg", "original_url": ""},
        ]
        result = unique_artworks(images, {2: {"same-content"}, 3: {"same-content"}})
        self.assertEqual([image["id"] for image in result], [1, 4])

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
