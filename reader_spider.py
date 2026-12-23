#!/usr/bin/env python3
"""
NEXUS READER SPIDER — general purpose page reader (no trading logic).

What it does:
  * crawl   : starting from one or more URLs, visits pages on the same site
              (bounded by depth / page count, respects robots.txt) and extracts
              title, headings, readable text, links and tables.
  * read    : reads one URL and prints/saves its content.
  * active  : reads the page the Firefox bridge last sent
              (~/.local/share/nexus-spider/active_page.json).
  * Results are saved as JSON (one file per run) and a Markdown summary.

Usage:
  python reader_spider.py read https://example.com
  python reader_spider.py crawl https://example.com --max-pages 30 --depth 2 --out results
  python reader_spider.py active
"""
from __future__ import annotations

import argparse
import json
import os
import re
import socket
import sys
import time
import urllib.robotparser
from collections import deque
from dataclasses import dataclass, field, asdict
from datetime import datetime
from html.parser import HTMLParser
from ipaddress import ip_address
from pathlib import Path
from urllib.parse import urljoin, urlparse, urldefrag

import requests

USER_AGENT = "NexusReaderSpider/0.6 (+personal use; respects robots.txt)"
ACTIVE_PAGE = Path.home() / ".local/share/nexus-spider/active_page.json"
SKIP_TAGS = {"script", "style", "noscript", "svg", "template", "iframe"}
NAV_HINT = re.compile(r"(^|[\s_-])(nav|menu|sidebar|footer|header|cookie|banner|share|social|breadcrumb)([\s_-]|$)", re.I)


# ─────────────────────────────────────────────────────────────
# Data model
# ─────────────────────────────────────────────────────────────

@dataclass
class PageResult:
    url: str
    title: str = ""
    description: str = ""
    headings: list[str] = field(default_factory=list)
    text: str = ""
    links: list[dict] = field(default_factory=list)
    tables: list[list[list[str]]] = field(default_factory=list)
    word_count: int = 0
    fetched_at: str = ""
    status: int = 0
    error: str = ""
    truncated: bool = False


# ─────────────────────────────────────────────────────────────
# HTML extraction (stdlib only)
# ─────────────────────────────────────────────────────────────

class _Extractor(HTMLParser):
    BLOCK = {"p", "div", "br", "li", "tr", "section", "article", "h1", "h2", "h3", "h4", "h5", "h6"}

    def __init__(self, base_url: str):
        super().__init__(convert_charrefs=True)
        self.base = base_url
        self.title_parts: list[str] = []
        self.description = ""
        self.headings: list[str] = []
        self.links: list[dict] = []
        self.tables: list[list[list[str]]] = []
        self._skip_depth = 0
        self._nav_depth = 0
        self._nav_markers: list[tuple[str, int]] = []
        self._tag_depths: dict[str, int] = {}
        self._in_title = False
        self._heading: list[str] | None = None
        self._text: list[str] = []
        self._a_href: str | None = None
        self._a_text: list[str] = []
        self._table: list[list[str]] | None = None
        self._row: list[str] | None = None
        self._cell: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        a = dict(attrs)
        if tag in SKIP_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth:
            return
        self._tag_depths[tag] = self._tag_depths.get(tag, 0) + 1
        cls = (a.get("class") or "") + " " + (a.get("id") or "")
        if tag in {"nav", "header", "footer", "aside", "form"} or NAV_HINT.search(cls):
            self._nav_markers.append((tag, self._tag_depths[tag]))
            self._nav_depth = len(self._nav_markers)
        if tag == "title":
            self._in_title = True
        if tag == "meta" and (a.get("name") or "").lower() == "description":
            self.description = (a.get("content") or "").strip()
        if tag in {"h1", "h2", "h3", "h4"}:
            self._heading = []
        if tag == "a" and a.get("href"):
            self._a_href = urljoin(self.base, a["href"])
            self._a_text = []
        if tag == "table":
            self._table = []
        if tag == "tr" and self._table is not None:
            self._row = []
        if tag in {"td", "th"} and self._row is not None:
            self._cell = []
        if tag in self.BLOCK:
            self._text.append("\n")

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in SKIP_TAGS:
            self._skip_depth = max(0, self._skip_depth - 1)
            return
        if self._skip_depth:
            return
        # Track nesting depth so an inner <div> cannot close an outer
        # <div class="site-header"> marker prematurely.
        depth = self._tag_depths.get(tag, 0)
        if depth:
            marker = (tag, depth)
            if marker in self._nav_markers:
                self._nav_markers.remove(marker)
                self._nav_depth = len(self._nav_markers)
            if depth == 1:
                self._tag_depths.pop(tag, None)
            else:
                self._tag_depths[tag] = depth - 1
        if tag == "title":
            self._in_title = False
        if tag in {"h1", "h2", "h3", "h4"} and self._heading is not None:
            h = _clean(" ".join(self._heading))
            if h:
                self.headings.append(h)
            self._heading = None
        if tag == "a" and self._a_href:
            label = _clean(" ".join(self._a_text))
            if label and not self._a_href.startswith(("javascript:", "mailto:")):
                self.links.append({"text": label[:120], "url": urldefrag(self._a_href)[0]})
            self._a_href = None
        if tag in {"td", "th"} and self._cell is not None and self._row is not None:
            self._row.append(_clean(" ".join(self._cell)))
            self._cell = None
            self._text.append(" | ")
        if tag == "tr" and self._row is not None and self._table is not None:
            if any(self._row):
                self._table.append(self._row)
            self._row = None
        if tag == "table" and self._table is not None:
            if self._table:
                self.tables.append(self._table)
            self._table = None
        if tag in self.BLOCK:
            self._text.append("\n")

    def handle_data(self, data):
        if self._skip_depth:
            return
        if self._in_title:
            self.title_parts.append(data)
            return
        if self._nav_depth:
            return
        if self._heading is not None:
            self._heading.append(data)
        if self._a_href:
            self._a_text.append(data)
        if self._cell is not None:
            self._cell.append(data)
        self._text.append(data)

    def text(self) -> str:
        raw = "".join(self._text)
        lines = [_clean(l) for l in raw.split("\n")]
        out, blank = [], False
        for l in lines:
            if not l:
                if not blank:
                    out.append("")
                blank = True
            else:
                out.append(l)
                blank = False
        return "\n".join(out).strip()


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def extract(html: str, url: str) -> PageResult:
    p = _Extractor(url)
    p.feed(html)
    text = p.text()
    return PageResult(
        url=url,
        title=_clean(" ".join(p.title_parts))[:300],
        description=_clean(p.description)[:500],
        headings=p.headings[:80],
        text=text[:30000],
        links=p.links[:300],
        tables=p.tables[:20],
        word_count=len(text.split()),
        fetched_at=datetime.now().isoformat(timespec="seconds"),
    )


# ─────────────────────────────────────────────────────────────
# Fetching with safety rules
# ─────────────────────────────────────────────────────────────

ALLOW_PRIVATE = os.environ.get("NEXUS_ALLOW_PRIVATE") == "1"  # set for intranet / local sites


def _is_public_url(url: str) -> bool:
    if ALLOW_PRIVATE:
        return urlparse(url).scheme in {"http", "https"}
    p = urlparse(url)
    if p.scheme not in {"http", "https"} or not p.hostname:
        return False
    host = p.hostname.lower()
    if host in {"localhost"} or host.endswith(".local"):
        return False
    if p.username or p.password:
        return False
    try:
        addresses = {ip_address(host)}
    except ValueError:
        try:
            port = p.port or (443 if p.scheme == "https" else 80)
            addresses = {
                ip_address(item[4][0])
                for item in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
            }
        except (OSError, ValueError):
            return False
    return bool(addresses) and all(address.is_global for address in addresses)


class Fetcher:
    def __init__(self, timeout: float = 12.0, max_bytes: int = 2_000_000, delay: float = 1.0):
        self.timeout = timeout
        self.max_bytes = max_bytes
        self.delay = delay
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"})
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
        self._last = 0.0

    def _safe_get(self, url: str, **kwargs):
        current = url
        for _ in range(6):
            if not _is_public_url(current):
                raise ValueError("Request or redirect target is not a public HTTP(S) address")
            response = self.session.get(current, allow_redirects=False, **kwargs)
            if response.status_code not in {301, 302, 303, 307, 308}:
                return response
            location = response.headers.get("location")
            if not location:
                return response
            response.close()
            current = urljoin(current, location)
        raise requests.TooManyRedirects("Too many redirects")

    def allowed_by_robots(self, url: str) -> bool:
        if not _is_public_url(url):
            return False
        p = urlparse(url)
        origin = f"{p.scheme}://{p.netloc}"
        if origin not in self._robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                r = self._safe_get(origin + "/robots.txt", timeout=self.timeout)
                try:
                    if r.status_code == 200:
                        rp.parse(r.text.splitlines())
                    elif r.status_code in (401, 403) or r.status_code >= 500:
                        self._robots[origin] = None  # fail closed
                        return False
                    else:
                        rp.parse([])
                    self._robots[origin] = rp
                finally:
                    r.close()
            except (requests.RequestException, ValueError, OSError):
                self._robots[origin] = None
        rp = self._robots[origin]
        return bool(rp and rp.can_fetch(USER_AGENT, url))

    def get(self, url: str) -> PageResult:
        if not _is_public_url(url):
            return PageResult(url=url, error="URL is not a public http(s) address")
        wait = self.delay - (time.time() - self._last)
        if wait > 0:
            time.sleep(wait)
        self._last = time.time()
        r = None
        try:
            r = self._safe_get(url, timeout=self.timeout, stream=True)
            ctype = r.headers.get("content-type", "").lower()
            if "html" not in ctype and "text" not in ctype:
                return PageResult(url=url, status=r.status_code, error=f"not a text page ({ctype or 'unknown'})")
            chunks, size = [], 0
            truncated = False
            for chunk in r.iter_content(16384):
                size += len(chunk)
                if size > self.max_bytes:
                    truncated = True
                    break
                chunks.append(chunk)
            html = b"".join(chunks).decode(r.encoding or "utf-8", errors="replace")
            res = extract(html, r.url)
            res.truncated = truncated
            res.status = r.status_code
            if r.status_code >= 400:
                res.error = f"HTTP {r.status_code}"
            return res
        except (requests.RequestException, ValueError, OSError) as e:
            return PageResult(url=url, error=str(e)[:200])
        finally:
            if r is not None:
                r.close()


# ─────────────────────────────────────────────────────────────
# Operations
# ─────────────────────────────────────────────────────────────

def read_one(url: str) -> PageResult:
    f = Fetcher()
    if not f.allowed_by_robots(url):
        return PageResult(url=url, error="blocked by robots.txt")
    return f.get(url)


def crawl(start_urls: list[str], max_pages: int = 20, max_depth: int = 1,
          same_site_only: bool = True, on_page=None, should_stop=None) -> list[PageResult]:
    fetcher = Fetcher()
    queue = deque((u, 0) for u in start_urls)
    seen: set[str] = set()
    seen_content: set[int] = set()
    results: list[PageResult] = []
    roots = {urlparse(u).hostname for u in start_urls}

    while queue and len(results) < max_pages:
        if should_stop and should_stop():
            break
        url, depth = queue.popleft()
        url = urldefrag(url)[0]
        if url in seen:
            continue
        seen.add(url)
        if not fetcher.allowed_by_robots(url):
            results.append(PageResult(url=url, error="blocked by robots.txt"))
            continue
        page = fetcher.get(url)
        fp = hash(page.text) if page.text else None
        if fp is not None and fp in seen_content:      # same page under another URL (e.g. "/" and "/index.html")
            continue
        if fp is not None:
            seen_content.add(fp)
        results.append(page)
        if on_page:
            on_page(page, len(results))
        else:
            print(f"[{len(results):>3}] {page.status or '---'} {page.word_count:>6}w  {page.url}", file=sys.stderr)
        if depth < max_depth and not page.error:
            for link in page.links:
                nxt = link["url"]
                if same_site_only and urlparse(nxt).hostname not in roots:
                    continue
                if nxt not in seen:
                    queue.append((nxt, depth + 1))
    return results


def read_active() -> PageResult | None:
    if not ACTIVE_PAGE.exists():
        return None

    try:
        raw = ACTIVE_PAGE.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        return PageResult(
            url=str(ACTIVE_PAGE),
            error=f"Unable to read active page data: {exc}",
        )

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        return PageResult(
            url=str(ACTIVE_PAGE),
            error=f"Invalid active page JSON: {exc.msg}",
        )

    if not isinstance(data, dict):
        return PageResult(
            url=str(ACTIVE_PAGE),
            error="Invalid active page data: expected a JSON object",
        )

    for field_name in ("url", "title", "text", "captured_at"):
        value = data.get(field_name, "")
        if not isinstance(value, str):
            return PageResult(
                url=str(ACTIVE_PAGE),
                error=f"Invalid active page data: '{field_name}' must be a string",
            )

    headings = data.get("headings", [])
    if not isinstance(headings, list) or not all(isinstance(item, str) for item in headings):
        return PageResult(
            url=str(ACTIVE_PAGE),
            error="Invalid active page data: 'headings' must be a list of strings",
        )

    links = data.get("links", [])
    if not isinstance(links, list) or not all(isinstance(item, dict) for item in links):
        return PageResult(
            url=str(ACTIVE_PAGE),
            error="Invalid active page data: 'links' must be a list of objects",
        )

    text = data.get("text", "")
    return PageResult(
        url=data.get("url", ""),
        title=data.get("title", ""),
        headings=headings,
        text=text,
        links=links,
        word_count=len(text.split()),
        fetched_at=data.get("captured_at", ""),
    )


# ─────────────────────────────────────────────────────────────
# Output
# ─────────────────────────────────────────────────────────────

def _unique_run_stamp(out_dir: Path) -> str:
    """Atomically reserve a unique JSON/Markdown output-name pair."""
    base = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    suffix = 0
    while True:
        candidate = base if suffix == 0 else f"{base}-{suffix:02d}"
        json_path = out_dir / f"run-{candidate}.json"
        md_path = out_dir / f"run-{candidate}.md"

        # O_EXCL makes creation atomic: concurrent processes cannot reserve
        # the same JSON filename. Reserve the matching Markdown path too.
        try:
            json_fd = os.open(json_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o666)
        except FileExistsError:
            suffix += 1
            continue

        try:
            md_fd = os.open(md_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o666)
        except FileExistsError:
            os.close(json_fd)
            json_path.unlink(missing_ok=True)
            suffix += 1
            continue
        except OSError:
            os.close(json_fd)
            json_path.unlink(missing_ok=True)
            raise

        os.close(json_fd)
        os.close(md_fd)
        return candidate


def save_run(results: list[PageResult], out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = _unique_run_stamp(out_dir)
    json_path = out_dir / f"run-{stamp}.json"
    json_path.write_text(json.dumps([asdict(r) for r in results], ensure_ascii=False, indent=2), encoding="utf-8")

    md = [f"# Reader run {stamp}", ""]
    for r in results:
        md.append(f"## {r.title or r.url}")
        md.append(f"- URL: {r.url}")
        if r.error:
            md.append(f"- Error: {r.error}")
        if r.truncated:
            md.append("- Content: truncated at the configured byte limit")
        md.append(f"- Words: {r.word_count}")
        if r.headings:
            md.append("- Headings: " + " | ".join(r.headings[:15]))
        md.append("")
        md.append(r.text[:2000] + ("…" if len(r.text) > 2000 else ""))
        md.append("")
    (out_dir / f"run-{stamp}.md").write_text("\n".join(md), encoding="utf-8")
    return json_path


def print_summary(r: PageResult) -> None:
    print(f"Title   : {r.title}")
    print(f"URL     : {r.url}")
    if r.error:
        print(f"Error   : {r.error}")
    print(f"Words   : {r.word_count}")
    if r.headings:
        print("Headings:")
        for h in r.headings[:20]:
            print(f"  - {h}")
    print("\n--- text (first 3000 chars) ---")
    print(r.text[:3000])


# ─────────────────────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────────────────────

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="NEXUS reader spider")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s_read = sub.add_parser("read", help="read one URL")
    s_read.add_argument("url")

    s_crawl = sub.add_parser("crawl", help="crawl from start URLs")
    s_crawl.add_argument("urls", nargs="+")
    s_crawl.add_argument("--max-pages", type=int, default=20)
    s_crawl.add_argument("--depth", type=int, default=1)
    s_crawl.add_argument("--any-site", action="store_true", help="follow links to other domains too")
    s_crawl.add_argument("--out", default="reader_results")

    sub.add_parser("active", help="read the page sent by the Firefox bridge")

    args = ap.parse_args(argv)

    if args.cmd == "read":
        r = read_one(args.url)
        print_summary(r)
    elif args.cmd == "crawl":
        results = crawl(args.urls, max_pages=args.max_pages, max_depth=args.depth,
                        same_site_only=not args.any_site)
        path = save_run(results, Path(args.out))
        ok = sum(1 for r in results if not r.error)
        print(f"\nDone: {ok}/{len(results)} pages read. Saved to {path}")
    elif args.cmd == "active":
        r = read_active()
        if r is None:
            print("No active page yet. Open a page in Firefox with the NEXUS bridge installed.")
            return 1
        print_summary(r)
    return 0


if __name__ == "__main__":
    sys.exit(main())
