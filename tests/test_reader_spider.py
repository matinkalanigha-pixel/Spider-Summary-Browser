import unittest

from unittest.mock import Mock, patch
import requests

from reader_spider import Fetcher, extract, _is_public_url


class ReaderSpiderExtractionTests(unittest.TestCase):
    def test_navigation_class_div_does_not_hide_following_article(self):
        html = """
        <html><head><title>Example</title></head><body>
          <div class="site-header">
            <div class="inner"><span>Navigation item</span></div>
          </div>
          <main><article><h1>Article heading</h1>
            <p>This is the main article content that should remain visible to the reader.</p>
          </article></main>
        </body></html>
        """
        page = extract(html, "https://example.com/")
        self.assertIn("Article heading", page.text)
        self.assertIn("main article content", page.text)
        self.assertNotIn("Navigation item", page.text)
        self.assertEqual(page.headings, ["Article heading"])

    def test_nested_navigation_containers_are_excluded(self):
        html = """
        <body>
          <nav><div class="menu"><span>Menu text</span></div></nav>
          <p>Readable article paragraph with enough words to be useful.</p>
        </body>
        """
        page = extract(html, "https://example.com/")
        self.assertNotIn("Menu text", page.text)
        self.assertIn("Readable article paragraph", page.text)

    def test_non_public_ip_addresses_are_rejected(self):
        self.assertFalse(_is_public_url("http://127.0.0.1/"))
        self.assertFalse(_is_public_url("http://192.168.1.10/"))
        self.assertFalse(_is_public_url("file:///etc/passwd"))

    def test_public_ip_address_is_accepted(self):
        self.assertTrue(_is_public_url("https://8.8.8.8/"))

    def test_extracts_links_and_description(self):
        html = """
        <html><head><meta name="description" content="A short description"></head>
        <body><p>Content paragraph.</p><a href="/about">About us</a></body></html>
        """
        page = extract(html, "https://example.com/")
        self.assertEqual(page.description, "A short description")
        self.assertEqual(page.links[0]["url"], "https://example.com/about")
        self.assertEqual(page.links[0]["text"], "About us")




class _FakeResponse:
    def __init__(self, content_type="text/html; charset=utf-8", body=None, text=""):
        self.status_code = 200
        self.headers = {"content-type": content_type}
        self.encoding = "utf-8"
        self.url = "https://example.com/"
        self._body = body if body is not None else [b"<html><body><p>Example content</p></body></html>"]
        self.text = text
        self.closed = False

    def iter_content(self, chunk_size):
        yield from self._body

    def close(self):
        self.closed = True


class _BrokenStreamResponse(_FakeResponse):
    def iter_content(self, chunk_size):
        raise requests.ConnectionError("simulated stream failure")
        yield b""  # Makes this function a generator.


class FetcherResponseCleanupTests(unittest.TestCase):
    def test_get_closes_response_after_success(self):
        fetcher = Fetcher(delay=0)
        response = _FakeResponse()
        fetcher._safe_get = Mock(return_value=response)

        with patch("reader_spider._is_public_url", return_value=True):
            result = fetcher.get("https://example.com/")

        self.assertEqual(result.status, 200)
        self.assertFalse(result.error)
        self.assertTrue(response.closed)

    def test_get_closes_response_for_non_text_content(self):
        fetcher = Fetcher(delay=0)
        response = _FakeResponse(content_type="application/pdf")
        fetcher._safe_get = Mock(return_value=response)

        with patch("reader_spider._is_public_url", return_value=True):
            result = fetcher.get("https://example.com/file.pdf")

        self.assertIn("not a text page", result.error)
        self.assertTrue(response.closed)

    def test_get_closes_response_when_streaming_fails(self):
        fetcher = Fetcher(delay=0)
        response = _BrokenStreamResponse()
        fetcher._safe_get = Mock(return_value=response)

        with patch("reader_spider._is_public_url", return_value=True):
            result = fetcher.get("https://example.com/")

        self.assertIn("simulated stream failure", result.error)
        self.assertTrue(response.closed)

    def test_robots_response_is_closed_after_reading(self):
        fetcher = Fetcher(delay=0)
        response = _FakeResponse(body=[], text="User-agent: *\nAllow: /\n")
        fetcher._safe_get = Mock(return_value=response)

        with patch("reader_spider._is_public_url", return_value=True):
            allowed = fetcher.allowed_by_robots("https://example.com/page")

        self.assertTrue(allowed)
        self.assertTrue(response.closed)


if __name__ == "__main__":
    unittest.main(verbosity=2)
