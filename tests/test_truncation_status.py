import unittest
from unittest.mock import Mock, patch

from reader_spider import Fetcher, PageResult


class FakeResponse:
    status_code = 200
    headers = {"content-type": "text/html; charset=utf-8"}
    encoding = "utf-8"
    url = "https://example.com/"

    def __init__(self, chunks):
        self._chunks = chunks
        self.closed = False

    def iter_content(self, chunk_size):
        yield from self._chunks

    def close(self):
        self.closed = True


class TruncationStatusTests(unittest.TestCase):
    def _run_fetch(self, chunks, max_bytes):
        fetcher = Fetcher(delay=0, max_bytes=max_bytes)
        response = FakeResponse(chunks)
        fetcher._safe_get = Mock(return_value=response)
        with patch("reader_spider._is_public_url", return_value=True), patch(
            "reader_spider.extract", return_value=PageResult(url=response.url, text="sample")
        ):
            result = fetcher.get(response.url)
        return result, response

    def test_marks_result_when_byte_limit_is_exceeded(self):
        result, response = self._run_fetch([b"12345678", b"abcdefgh"], 10)
        self.assertTrue(result.truncated)
        self.assertTrue(response.closed)

    def test_does_not_mark_result_when_content_fits(self):
        result, response = self._run_fetch([b"12345"], 10)
        self.assertFalse(result.truncated)
        self.assertTrue(response.closed)

    def test_truncation_flag_defaults_to_false(self):
        result = PageResult(url="https://example.com/")
        self.assertFalse(result.truncated)


if __name__ == "__main__":
    unittest.main(verbosity=2)
