import json
import os
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient

from backend import database
from backend.image_ai.settings import EMBEDDING_DIM, MODEL_NAME, MODEL_REVISION, TAG_SET_ID
from backend.main import app
from backend.tutorials.cache import SearchCache
from backend.tutorials.matching import Video, describe_artwork, rank_curated
from backend.tutorials.youtube import YouTubeSearch

MOUNTAIN_ID = 1366919
UNKNOWN_ID = 90000001
FAKE_KEY = "example-key-for-tests"


def json_response(payload):
    return BytesIO(json.dumps(payload).encode())


def video_details(video_id, title, visibility="public", upload="processed"):
    return {
        "id": video_id,
        "snippet": {
            "title": title, "channelTitle": "Example channel",
            "thumbnails": {"medium": {"url": f"https://i.ytimg.com/vi/{video_id}/mqdefault.jpg"}},
        },
        "status": {"privacyStatus": visibility, "uploadStatus": upload},
    }


class TutorialTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = patch.object(database, "DB_PATH", Path(directory.name) / "test.sqlite3")
        path.start()
        self.addCleanup(path.stop)
        key = patch.dict(os.environ, {"YOUTUBE_API_KEY": ""})
        key.start()
        self.addCleanup(key.stop)

    def test_curated_tutorials_without_key_and_invalid_ids(self):
        with patch("backend.tutorials.youtube.urlopen") as remote, TestClient(app) as client:
            response = client.get(f"/api/images/{MOUNTAIN_ID}/tutorials")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.headers["cache-control"], "no-store")
            payload = response.json()
            self.assertEqual(payload["source"], "curated")
            self.assertEqual(payload["youtube_status"], "disabled")
            self.assertTrue(1 <= len(payload["tutorials"]) <= 3)
            for item in payload["tutorials"]:
                self.assertEqual(item["link_type"], "video")
                self.assertEqual(item["url"], f"https://www.youtube.com/watch?v={item['id']}")
                self.assertIn("mountain landscape", item["match_explanation"])
                self.assertTrue(item["thumbnail_url"].startswith("https://i.ytimg.com/"))
            self.assertEqual(client.get("/api/images/1/tutorials").status_code, 404)
            self.assertEqual(client.get("/api/images/invalid/tutorials").status_code, 422)
            self.assertEqual(client.get("/api/images/999999999999999999999/tutorials").status_code, 422)
            remote.assert_not_called()

    def test_curated_ranking_prefers_medium_technique_and_subject(self):
        art = describe_artwork({"medium": "Pencil Sketch", "title": "Portrait shading", "category": "Art"}, ["Watercolor painting"])
        wrong_medium = Video("not-actual1", "Watercolor portrait shading", "", "")
        generic = Video("not-actual2", "Graphite tools", "", "")
        portrait = Video("not-actual3", "Pencil portrait drawing", "", "")
        shading = Video("not-actual4", "Graphite portrait shading", "", "")
        matches = rank_curated(art, [wrong_medium, generic, portrait, shading])
        self.assertEqual([video for video, _ in matches], [shading, portrait])
        self.assertEqual(matches[0][1], "Matches pencil, shading and portrait.")
        self.assertEqual(art.search_terms(), ("pencil", "shading", "portrait"))

    def test_empty_results_and_matching_current_clip_tags(self):
        with TestClient(app) as client:
            with database.database() as db:
                db.execute("""
                    INSERT INTO images (id, title, category, url, attribution, source_url, shape, position, medium)
                    VALUES (?, 'Reference', 'Other', '/sample.png', 'Artist', 'https://example.org', 0, 99, 'Photography')
                """, (UNKNOWN_ID,))
            url = f"/api/images/{UNKNOWN_ID}/tutorials"
            self.assertIsNone(client.get(url).json()["source"])
            self.assertEqual(client.get(url).json()["tutorials"], [])
            with database.database() as db:
                db.execute("INSERT INTO image_embeddings VALUES (?, ?, ?, 'mock', ?, ?)",
                           (UNKNOWN_ID, MODEL_NAME, MODEL_REVISION, TAG_SET_ID, bytes(4 * EMBEDDING_DIM)))
                db.execute("INSERT INTO image_ai_tags VALUES (?, 'Mountain landscape', 0.3)", (UNKNOWN_ID,))
            self.assertEqual(client.get(url).json()["source"], "curated")
            with database.database() as db:
                db.execute("UPDATE image_embeddings SET model_revision = 'old' WHERE image_id = ?", (UNKNOWN_ID,))
            self.assertEqual(client.get(url).json()["tutorials"], [])

    def test_live_results_are_cached_and_unavailable_videos_are_excluded(self):
        ids = ["testvideo01", "testvideo02", "testvideo03", "testvideo04", "testvideo05", "testvideo06"]
        with patch.dict(os.environ, {"YOUTUBE_API_KEY": FAKE_KEY}), TestClient(app) as client:
            fetch = Mock(side_effect=[
                [{"id": {"videoId": video_id}} for video_id in [*ids, ids[0]]],
                [video_details(ids[4], "Removed", upload="deleted"), video_details(ids[3], "Mountain landscape painting tutorial"),
                 video_details(ids[1], "Private", visibility="private"), video_details(ids[0], "Mountain landscape drawing tutorial"), video_details(ids[5], "Portrait shading tutorial")],
            ])
            app.state.youtube_search.fetch = fetch
            url = f"/api/images/{MOUNTAIN_ID}/tutorials"
            response = client.get(url)
            payload = response.json()
            self.assertNotIn(FAKE_KEY, response.text)
            self.assertEqual(payload["source"], "youtube")
            self.assertEqual(payload["youtube_status"], "available")
            self.assertEqual([item["id"] for item in payload["tutorials"]], [ids[0], ids[3]])
            self.assertEqual(payload["tutorials"][0]["title"], "Mountain landscape drawing tutorial")
            self.assertEqual(payload["tutorials"][0]["match_explanation"],
                             "Searched YouTube for mountain landscape.")
            self.assertEqual(client.get(url).json(), payload)
            self.assertEqual(fetch.call_count, 2)
            request = fetch.call_args_list[0].args
            self.assertEqual(request[0], "search")
            self.assertEqual(request[1]["order"], "relevance")
            self.assertIn("mountain landscape art tutorial", request[1]["q"])

    def test_precise_medium_subject_deduplication_and_cache_keys(self):
        watercolor = {"medium": "Watercolour on paper", "title": "Snowy mountains", "category": "Nature"}
        graphite = {"medium": "Graphite on paper", "title": "Pencil portrait shading", "category": "Portraits"}
        forest = {"medium": "Watercolour", "title": "Forest by a river", "category": "Nature"}
        art = describe_artwork(watercolor, ["Mountain landscape", "Forest scene"])
        forest_art = describe_artwork(forest, ["Mountain landscape"])
        pencil = describe_artwork(graphite, ["Watercolor painting"])
        from backend.tutorials.curated import CURATED

        mountains = [video.video_id for video, _ in rank_curated(art, CURATED + CURATED)]
        forest_videos = [video.video_id for video, _ in rank_curated(forest_art, CURATED)]
        portraits = [video.video_id for video, _ in rank_curated(pencil, CURATED)]
        self.assertEqual(len(mountains), len(set(mountains)))
        self.assertTrue(mountains and forest_videos and portraits)
        self.assertFalse(set(mountains) & set(forest_videos))
        self.assertFalse(set(mountains) & set(portraits))
        self.assertIn("snow", art.search_terms())

        client = YouTubeSearch(FAKE_KEY, fetch=Mock(return_value=[]))
        for profile in (art, forest_art, pencil, art):
            client.search(" ".join((*profile.search_terms(), "art tutorial")))
        self.assertEqual(client.fetch.call_count, 3)

    def test_quota_error_uses_curated_and_cools_down_without_exposing_key(self):
        upstream = HTTPError("https://www.googleapis.com/youtube/v3/search", 403, "quota error", {},
                             json_response({"error": {"errors": [{"reason": "quotaExceeded"}]}}))
        with patch.dict(os.environ, {"YOUTUBE_API_KEY": FAKE_KEY}), TestClient(app) as client:
            with patch("backend.tutorials.youtube.urlopen", side_effect=upstream) as fetch:
                for image_id in (MOUNTAIN_ID, 775201):
                    response = client.get(f"/api/images/{image_id}/tutorials")
                    payload = response.json()
                    self.assertEqual(payload["youtube_status"], "unavailable")
                    self.assertEqual(payload["source"], "curated")
                    self.assertNotIn(FAKE_KEY, response.text)
                fetch.assert_called_once()
                request = fetch.call_args.args[0]
                self.assertEqual(request.get_header("X-goog-api-key"), FAKE_KEY)
                self.assertNotIn("key", parse_qs(urlparse(request.full_url).query))

    def test_empty_youtube_search_is_cached_until_ttl(self):
        clock = Mock(return_value=0)
        fetch = Mock(return_value=[])
        cache = SearchCache(ttl=6, max_entries=2, clock=clock)
        youtube = YouTubeSearch(FAKE_KEY, fetch=fetch, clock=clock, cache=cache)
        self.assertEqual(youtube.search("watercolor art tutorial"), ())
        self.assertEqual(youtube.search("watercolor art tutorial"), ())
        fetch.assert_called_once()
        clock.return_value = 7
        cache.prune()
        self.assertFalse(cache.entries)
        self.assertEqual(youtube.search("watercolor art tutorial"), ())
        self.assertEqual(fetch.call_count, 2)


if __name__ == "__main__":
    unittest.main()
