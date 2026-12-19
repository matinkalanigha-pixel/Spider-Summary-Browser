import unittest

from reader_spider import extract, _is_public_url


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


if __name__ == "__main__":
    unittest.main(verbosity=2)
