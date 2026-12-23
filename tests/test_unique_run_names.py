import tempfile
from concurrent.futures import ThreadPoolExecutor
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from reader_spider import save_run


class FixedDateTime:
    @staticmethod
    def now():
        return datetime(2026, 12, 23, 12, 0, 0, 123456)


class UniqueRunNameTests(unittest.TestCase):
    def test_same_timestamp_never_overwrites_previous_run(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            out_dir = Path(temp_dir)
            with patch("reader_spider.datetime", FixedDateTime):
                first = save_run([], out_dir)
                second = save_run([], out_dir)
            self.assertNotEqual(first, second)
            self.assertTrue(first.exists())
            self.assertTrue(second.exists())
            self.assertTrue(first.with_suffix(".md").exists())
            self.assertTrue(second.with_suffix(".md").exists())

    def test_concurrent_runs_never_overwrite_outputs(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            out_dir = Path(temp_dir)
            with patch("reader_spider.datetime", FixedDateTime):
                with ThreadPoolExecutor(max_workers=8) as executor:
                    paths = list(executor.map(lambda _: save_run([], out_dir), range(32)))

            self.assertEqual(len(set(paths)), 32)
            self.assertEqual(len(list(out_dir.glob("run-*.json"))), 32)
            self.assertEqual(len(list(out_dir.glob("run-*.md"))), 32)
            self.assertTrue(all(path.is_file() for path in paths))


if __name__ == "__main__":
    unittest.main(verbosity=2)
