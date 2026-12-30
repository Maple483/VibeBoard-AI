from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import database
from backend.main import app

ARTWORK = 850001001


class PublicLikeTests(TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.object(database, "DB_PATH", Path(folder) / "likes.sqlite3"))

    def test_legacy_likes_and_browser_identity_survive_restart(self):
        database.initialize()
        with database.database() as db:
            db.execute("INSERT INTO likes VALUES (1, ?)", (ARTWORK,))
            db.execute("UPDATE users SET onboarded=1 WHERE id=1")
        with TestClient(app) as existing:
            response = existing.get("/api/interests")
            self.assertTrue(response.json()["onboarded"])
            self.assertIn("HttpOnly", response.headers["set-cookie"])
            self.assertIn("SameSite=strict", response.headers["set-cookie"])
            image = existing.get(f"/api/images/{ARTWORK}").json()
            self.assertEqual((image["liked"], image["like_count"]), (True, 1))
            cookies = existing.cookies
        with TestClient(app, cookies=cookies) as same_browser:
            self.assertEqual(same_browser.get("/api/likes").json()[0]["id"], ARTWORK)
            self.assertEqual(same_browser.get("/api/likes").json()[0]["like_count"], 1)
        with TestClient(app) as other:
            self.assertFalse(other.get("/api/interests").json()["onboarded"])
            image = other.get(f"/api/images/{ARTWORK}").json()
            self.assertEqual((image["liked"], image["like_count"]), (False, 1))
            self.assertEqual(other.get("/api/likes").json(), [])

    def test_distinct_counts_and_api_does_not_take_a_client_user_id(self):
        with TestClient(app) as first, TestClient(app) as second:
            url = f"/api/images/{ARTWORK}/like"
            self.assertEqual(first.put(url).json(), {"liked": True, "like_count": 1})
            self.assertEqual(first.put(url).json(), {"liked": True, "like_count": 1})
            spoof = second.delete(url, params={"user_id": 1}, headers={"X-User-Id": "1"}).json()
            self.assertEqual(spoof, {"liked": False, "like_count": 1})
            self.assertEqual(second.put(url).json(), {"liked": True, "like_count": 2})
            catalog = first.get("/api/gallery", params={"style": "Cartoon"}).json()["images"]
            self.assertEqual(next(item["like_count"] for item in catalog if item["id"] == ARTWORK), 2)
            self.assertEqual(second.delete(url).json(), {"liked": False, "like_count": 1})
            self.assertEqual(second.delete(url).json(), {"liked": False, "like_count": 1})
            self.assertTrue(first.get(f"/api/images/{ARTWORK}").json()["liked"])
            self.assertEqual(first.delete(url).json(), {"liked": False, "like_count": 0})
            with database.database() as db:
                events = db.execute(
                    "SELECT kind, COUNT(*) FROM interaction_events WHERE image_id=? GROUP BY kind",
                    (ARTWORK,),
                )
                self.assertEqual(dict(events), {"like": 2, "unlike": 2})

    def test_only_the_current_profile_can_open_its_moodboards(self):
        with TestClient(app) as first, TestClient(app) as second:
            board = first.post("/api/moodboards", json={"name": "Local references"}).json()
            self.assertEqual(second.get(f"/api/moodboards/{board['id']}").status_code, 404)
            self.assertEqual(second.get("/api/moodboards").json(), [])
