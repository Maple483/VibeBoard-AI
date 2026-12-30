import os
import unittest
from dataclasses import replace
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image

from backend import database
from backend.artwork.importer import import_artworks, persist_artwork, prepare_image
from backend.artwork.sources import from_aic, from_cma, from_met
from backend.main import app


MET = {
    "isPublicDomain": True,
    "objectID": 123,
    "title": "Mountain Study",
    "artistDisplayName": "Example Artist",
    "medium": "Watercolor on paper",
    "primaryImage": "https://images.metmuseum.org/example/Archive - full.jpg",
    "primaryImageSmall": "https://images.metmuseum.org/example/Archive - web.jpg",
}
AIC = {
    "is_public_domain": True, "id": 456, "title": "Still Life", "artist_title": "Example Artist",
    "medium_display": "Oil on canvas", "image_id": "11111111-2222-3333-4444-555555555555",
}


def png(color):
    output = BytesIO()
    Image.new("RGB", (1600, 800), color).save(output, "PNG")
    return output.getvalue()


class FakeMuseum:
    def __init__(self, records):
        self.items = records
        self.downloads = []

    def records(self, source, query, known):
        yield from (item for item in self.items if item.source_id not in known)

    def read(self, url, max_bytes):
        self.downloads.append(url)
        return png("red" if "Archive" in url else "blue")


class ArtworkTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        variables = patch.dict(os.environ, {"YOUTUBE_API_KEY": ""})
        variables.start()
        self.addCleanup(variables.stop)
        db = patch.object(database, "DB_PATH", self.root / "gallery.sqlite3")
        db.start()
        self.addCleanup(db.stop)

    def test_only_verified_public_domain_images_are_accepted(self):
        self.assertIsNone(from_met({**MET, "isPublicDomain": "true"}))
        self.assertIsNone(from_met({**MET, "primaryImage": "http://example.com/test.jpg", "primaryImageSmall": ""}))
        self.assertIsNone(from_aic({**AIC, "is_public_domain": False}))
        self.assertIsNone(from_aic({**AIC, "image_id": "../bad"}))
        met = from_met(MET)
        aic = from_aic(AIC)
        self.assertIn("Archive%20-%20web.jpg", met.preview_url)
        self.assertEqual(met.category, "Nature")
        self.assertEqual(aic.category, "Still Life")
        self.assertEqual(met.license, "CC0 1.0")
        self.assertEqual(aic.license, "CC0 1.0")
        cma_row = {
            "id": 789, "share_license_status": "CC0", "title": "Portrait",
            "url": "https://clevelandart.org/art/1.2",
            "images": {"web": {"url": "https://openaccess-cdn.clevelandart.org/1.2_web.jpg"}},
        }
        self.assertEqual(from_cma(cma_row).category, "Portraits")
        self.assertIsNone(from_cma({**cma_row, "share_license_status": "Copyrighted"}))

    def test_import_resizes_and_deduplicates_and_can_resume(self):
        first = from_met(MET)
        duplicate = replace(first, source_id=124)
        second = replace(first, source_id=125, preview_url="https://images.metmuseum.org/second.jpg")
        client = FakeMuseum([first, duplicate, second])

        count = import_artworks("met", 2, query="mountains", public_dir=self.root, client=client)
        self.assertEqual(count, 2)
        path = self.root / "photos/imported/met-123.jpg"
        with Image.open(path) as preview:
            self.assertEqual(preview.size, (1000, 500))
        with database.database() as db:
            rows = db.execute("""
                SELECT a.source_id, i.artist, i.original_url, i.license FROM artwork_imports a
                JOIN images i ON i.id = a.image_id ORDER BY a.source_id
            """).fetchall()
        self.assertEqual([row["source_id"] for row in rows], [123, 125])
        self.assertEqual(rows[0]["artist"], MET["artistDisplayName"])
        self.assertIn("full.jpg", rows[0]["original_url"])
        self.assertEqual(rows[0]["license"], "CC0 1.0")
        self.assertEqual(import_artworks("met", 2, query="mountains", public_dir=self.root,
                                         client=FakeMuseum([])), 2)
        path.unlink()
        self.assertEqual(import_artworks("met", 2, query="mountains", public_dir=self.root,
                                         client=FakeMuseum([first, second])), 2)
        self.assertTrue(path.is_file())

        same_content, shape = prepare_image(png("red"))
        self.assertFalse(persist_artwork(from_aic(AIC), same_content, shape, self.root))
        other_content, shape = prepare_image(png("green"))
        self.assertFalse(persist_artwork(first, other_content, shape, self.root))

    def test_likes_use_existing_state_after_import_and_restart(self):
        with TestClient(app) as client:
            self.assertEqual(client.get("/api/likes").json(), [])
            client.put("/api/images/775201/like").raise_for_status()
            client.put("/api/images/1366919/like").raise_for_status()
            board = client.post("/api/moodboards", json={"name": "Saved reference"}).json()
            client.put(f"/api/moodboards/{board['id']}/images/775201").raise_for_status()
            cookies = client.cookies
        import_artworks("met", 1, query="mountains", public_dir=self.root, client=FakeMuseum([from_met(MET)]))
        with TestClient(app, cookies=cookies) as client:
            self.assertEqual([item["id"] for item in client.get("/api/likes").json()], [1366919, 775201])
            client.delete("/api/images/775201/like").raise_for_status()
            self.assertEqual([item["id"] for item in client.get("/api/likes").json()], [1366919])
            self.assertEqual([item["id"] for item in client.get(f"/api/moodboards/{board['id']}").json()["images"]],
                             [775201])
            self.assertEqual(client.get("/api/images?q=Example Artist").json()[0]["title"], "Mountain Study")
            self.assertTrue(client.get("/api/recommendations?limit=2").json())


if __name__ == "__main__":
    unittest.main()
