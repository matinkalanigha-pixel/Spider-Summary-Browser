import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from reader_spider import PageResult, read_active


class ReadActiveDataTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.active_file = Path(self.temp_dir.name) / "active_page.json"

    def tearDown(self):
        self.temp_dir.cleanup()

    def read_from_temp_file(self):
        with patch("reader_spider.ACTIVE_PAGE", self.active_file):
            return read_active()

    def test_missing_active_page_returns_none(self):
        self.assertIsNone(self.read_from_temp_file())

    def test_valid_active_page_is_loaded(self):
        payload = {
            "url": "https://example.com/",
            "title": "Example",
            "headings": ["Welcome"],
            "text": "Hello from the active page",
            "links": [{"text": "About", "url": "https://example.com/about"}],
            "captured_at": "2026-12-23T12:00:00",
        }
        self.active_file.write_text(json.dumps(payload), encoding="utf-8")

        result = self.read_from_temp_file()

        self.assertIsInstance(result, PageResult)
        self.assertEqual(result.url, payload["url"])
        self.assertEqual(result.title, payload["title"])
        self.assertEqual(result.headings, payload["headings"])
        self.assertEqual(result.text, payload["text"])
        self.assertEqual(result.links, payload["links"])
        self.assertEqual(result.word_count, 5)
        self.assertEqual(result.fetched_at, payload["captured_at"])
        self.assertFalse(result.error)

    def test_malformed_json_returns_error_instead_of_raising(self):
        self.active_file.write_text('{"url": ', encoding="utf-8")

        result = self.read_from_temp_file()

        self.assertIsInstance(result, PageResult)
        self.assertIn("Invalid active page JSON", result.error)

    def test_invalid_utf8_returns_read_error_instead_of_raising(self):
        self.active_file.write_bytes(b"\xff\xfe\xfa")

        result = self.read_from_temp_file()

        self.assertIsInstance(result, PageResult)
        self.assertIn("Unable to read active page data", result.error)

    def test_non_object_json_returns_validation_error(self):
        self.active_file.write_text('["not", "an", "object"]', encoding="utf-8")

        result = self.read_from_temp_file()

        self.assertIn("expected a JSON object", result.error)

    def test_invalid_string_field_returns_validation_error(self):
        self.active_file.write_text(json.dumps({"url": 42}), encoding="utf-8")

        result = self.read_from_temp_file()

        self.assertIn("'url' must be a string", result.error)

    def test_invalid_headings_shape_returns_validation_error(self):
        self.active_file.write_text(json.dumps({"headings": "not-a-list"}), encoding="utf-8")

        result = self.read_from_temp_file()

        self.assertIn("'headings' must be a list of strings", result.error)

    def test_invalid_links_shape_returns_validation_error(self):
        self.active_file.write_text(json.dumps({"links": ["not-an-object"]}), encoding="utf-8")

        result = self.read_from_temp_file()

        self.assertIn("'links' must be a list of objects", result.error)


if __name__ == "__main__":
    unittest.main(verbosity=2)
