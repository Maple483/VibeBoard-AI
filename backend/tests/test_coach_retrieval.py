import sqlite3
from unittest import TestCase

from backend.coach.ingest import ingest
from backend.coach.retrieval import rank
from backend.scripts.evaluate_coach import CASES


class CoachRetrievalTests(TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row

    def test_ingestion_and_expected_sources(self):
        self.assertEqual(ingest(self.db), 16)
        self.assertEqual(ingest(self.db), 16)
        for question, style, expected in CASES:
            with self.subTest(expected=expected):
                result = rank(self.db, question, styles=(style,))
                self.assertIn(expected, [item["document_id"] for item in result])
                self.assertTrue(all(item["style"] in (style, "All") for item in result))
                self.assertTrue(all(item["license_url"].startswith("https://") for item in result))

    def test_medium_rerank_and_citation(self):
        matches = rank(self.db, "hatching and shading", medium="ink")
        self.assertEqual(matches[0]["document_id"], "getty-hatching")
        self.assertIn("Getty Museum", matches[0]["attribution"])
        self.assertTrue(matches[0]["source_url"].endswith("portraits_lesson03.html"))
        self.assertEqual(rank(self.db, "hatching a portrait", styles=("Architectural Drawing",)), [])
        self.assertEqual(rank(self.db, "configure a PostgreSQL server"), [])
