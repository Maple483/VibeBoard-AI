import json
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError

from fastapi.testclient import TestClient
from PIL import Image

from backend import database
from backend.main import app
from backend.tutorials.matching import Video

REGION = {"left": 0, "top": 0, "right": .5, "bottom": 1}
LINE = 850001007
BUILDING = 850001011


class CoachAPITests(TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.object(database, "DB_PATH", Path(folder) / "coach.sqlite3"))
        self.client = self.enterContext(TestClient(app))
        self.enterContext(patch.dict("os.environ", {
            "VIBEBOARD_COACH_PROVIDER": "openai", "OPENAI_API_KEY": "", "VIBEBOARD_COACH_CLIP": "0",
        }))

    def ask(self, question, artwork=LINE, **fields):
        return self.client.post(f"/api/images/{artwork}/coach/questions",
                                json={"region": REGION, "question": question, **fields})

    def test_region_measurement_uses_stored_source_pixels(self):
        image = Image.new("RGB", (80, 40), "#BA1302")
        image.paste("#041ECD", (40, 0, 80, 40))
        with BytesIO() as file:
            image.save(file, "PNG")
            data = file.getvalue()
        with patch("backend.image_ai.regions.local_artwork_bytes", return_value=data):
            response = self.client.post(f"/api/images/{LINE}/coach/region", json=REGION).json()
            self.assertEqual((response["width"], response["height"]), (40, 40))
            self.assertEqual(response["palette"], [{"hex": "#BA1302", "rgb": [186, 19, 2], "percentage": 100.0}])
            measured = self.ask("What colours are present here?").json()
            self.assertEqual(measured["generation_status"], "measured")
            self.assertIn("#BA1302", measured["explanation"])
            self.assertEqual(measured["citations"], [])

    def test_fallback_references_citations_and_follow_up(self):
        first = self.ask("How can I use cross-hatching in a portrait?").json()
        self.assertEqual(first["generation_status"], "disabled")
        self.assertEqual(first["citations"][0]["document_id"], "getty-hatching")
        self.assertEqual(first["source_ids"], [first["citations"][0]["id"]])
        self.assertTrue(first["materials"] and first["steps"])
        follow_up = self.ask("What about materials?", history=["How can I use cross-hatching in a portrait?"]).json()
        self.assertEqual(follow_up["source_ids"], first["source_ids"])
        next_turn = self.ask("Can you explain step 2?", history=[
            "How can I use cross-hatching in a portrait?", "What about materials?",
        ]).json()
        self.assertEqual(next_turn["source_ids"], first["source_ids"])
        unknown = self.ask("How do I install PostgreSQL?").json()
        self.assertEqual(unknown["generation_status"], "insufficient")
        self.assertEqual(unknown["citations"], [])
        self.assertIn("cannot establish", unknown["material_note"])

    def test_knowledge_and_crop_validation(self):
        data = self.client.get("/api/coach/knowledge", params={
            "q": "building corner two vanishing points", "style": "Architectural Drawing",
        }).json()
        self.assertEqual(data["sources"][0]["document_id"], "two-point")
        self.assertEqual(self.ask("perspective", artwork=850001001).status_code, 422)
        self.assertEqual(self.ask("perspective", artwork=999999).status_code, 404)
        bad = self.client.post(f"/api/images/{BUILDING}/coach/region", json={**REGION, "right": .0005})
        self.assertEqual(bad.status_code, 422)

    def test_vision_quotes_only_provided_sources_and_handles_quota(self):
        def reply(ids):
            answer = {"explanation": "Draw light guides.", "materials": ["Pencil"],
                      "steps": ["Set the horizon."], "source_ids": ids}
            return {"output": [{"content": [{"type": "output_text", "text": json.dumps(answer)}]}]}

        with patch.dict("os.environ", {"OPENAI_API_KEY": "test-only-placeholder"}):
            with patch("backend.coach.generation.post_json", return_value=reply(["two-point-1"])) as provider:
                result = self.ask("How do I use two-point perspective for a building corner?", artwork=BUILDING).json()
                self.assertEqual(result["generation_status"], "generated")
                self.assertEqual(result["citations"][0]["id"], "two-point-1")
                self.assertFalse(provider.call_args.args[1]["store"])
            with patch("backend.coach.generation.post_json", return_value=reply(["made-up-source"])):
                result = self.ask("How do I use two-point perspective for a building corner?", artwork=BUILDING).json()
                self.assertEqual(result["generation_status"], "insufficient")
                self.assertEqual(result["citations"][0]["document_id"], "two-point")
            with patch("backend.coach.generation.post_json", side_effect=HTTPError("url", 429, "quota", {}, None)):
                result = self.ask("How do I use two-point perspective for a building corner?", artwork=BUILDING).json()
                self.assertEqual(result["generation_status"], "quota")
                self.assertTrue(result["references"])
            with patch("backend.coach.generation.post_json", side_effect=TimeoutError):
                result = self.ask("How do I use two-point perspective for a building corner?", artwork=BUILDING).json()
                self.assertEqual(result["generation_status"], "unavailable")
                self.assertTrue(result["references"])

    def test_tutorial_uses_validated_technique_and_crop_hints(self):
        video = Video("Ywf4sG1mXds", "How to draw a building in perspective", "Example", "", "Perspective tutorial")
        with patch("backend.routes.coach.region_hints", return_value=["building"]), patch.object(
            app.state.youtube_search, "api_key", "test-only-placeholder"
        ), patch.object(app.state.youtube_search, "search", return_value=[video]) as search:
            response = self.client.post(f"/api/images/{BUILDING}/coach/tutorials",
                                        json={"region": REGION, "question": "How do I draw the perspective?"})
            self.assertEqual(response.status_code, 200)
            self.assertIn("perspective", search.call_args.args[0])
            self.assertIn("building", search.call_args.args[0])
            self.assertEqual(response.json()["tutorials"][0]["id"], video.video_id)
