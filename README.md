# Spider Summary Browser

A Python desktop web reader with an animated eight-legged spider, page-text extraction, and extractive summaries. The project is based on **NEXUS-SPIDER v0.39**.

The application can open public web pages in its built-in browser, scan and collect notable text, and show a summary. An optional Firefox extension can send the active tab's page text to the application. A separate command-line tool can read pages or perform a bounded crawl.

## Contributors

- [matin.kalanigha-pixel](https://github.com/matinkalanigha-pixel)
- [GitHub Copilot](https://github.com/features/copilot)

<p align="center">
  <img
    src="GAIT-CYCLE-v0.39.gif"
    alt="Animated preview of the eight-legged spider"
    width="720"
  >
</p>

<p align="center">
  <a href="https://github.com/matinkalanigha-pixel/Spider-Summary-Browser/actions/workflows/tests.yml">
    <img
      src="https://github.com/matinkalanigha-pixel/Spider-Summary-Browser/actions/workflows/tests.yml/badge.svg?branch=main"
      alt="Python unit tests"
    >
  </a>
  <a href="LICENSE">
    <img
      src="https://img.shields.io/badge/License-MIT-yellow.svg"
      alt="MIT License"
    >
  </a>
  <img
    src="https://img.shields.io/badge/Python-3.10%2B-blue?logo=python&logoColor=white"
    alt="Python 3.10+"
  >
</p>

## Features

- Animated spider with eight articulated legs, inverse-kinematics leg joints, and a walking gait.
- Built-in web view with page scanning, text-target selection, and scrolling.
- Extractive summarization that ranks and de-duplicates sentences; it works without an AI model.
- Optional refinement using a language model installed locally on your computer.
- Optional Firefox WebExtension and native-messaging bridge for capturing the active tab.
- Separate reader CLI for extracting page text and crawling within configured page and depth limits.
- Experimental technical analysis for supported TradingView chart pages, using Yahoo Finance market data. This is informational only, not financial advice.

## Requirements

- Python 3.10 or later.
- Debian/Ubuntu Linux for the supplied `install.sh` setup script; it uses `apt-get` and `sudo`.
- Firefox is needed only for the optional Firefox integration.

The Python dependencies for the desktop application and preview generator are listed in `requirements.txt` (PySide6, Qt WebEngine, requests, and Pillow).

## Installation and launch

```bash
git clone https://github.com/matinkalanigha-pixel/Spider-Summary-Browser.git
cd Spider-Summary-Browser
bash install.sh
bash run.sh
```

`install.sh` creates `.venv`, installs `requirements.txt`, and registers the Firefox native-messaging host for the current user. It does **not** automatically install or enable the Firefox extension. The installer uses `sudo` to install Python virtual-environment packages through `apt-get`.

In the application, enter a public website URL to open and scan it. The initial extractive summary does not require an AI model. Select **Send summary** to save the current summary as a Markdown file in `reader_results/` and copy it to the clipboard.

## Optional Firefox integration

After running `install.sh`:

1. In Firefox, open `about:debugging#/runtime/this-firefox`.
2. Select **Load Temporary Add-on**.
3. Choose `extension/manifest.json`.
4. Open or switch to a website tab. The extension sends the active page's readable text to the local native host.

The extension is loaded temporarily and may need to be loaded again after Firefox restarts. Browser-internal pages and other restricted pages cannot be captured.

## Optional local language model

The built-in extractive summary works without a model. To enable model-generated refinement, install a compatible local backend and model separately, then set `NEXUS_LOCAL_MODEL` to a local model path before launching the application:

```bash
export NEXUS_LOCAL_MODEL="/path/to/model.gguf"
bash run.sh
```

GGUF models use `llama-cpp-python`. A local Hugging Face model directory uses `transformers` and `torch`. These packages and model files are **not** installed by `install.sh` and are not listed in `requirements.txt`; choose and install them separately in `.venv` if needed. Model support is experimental and depends on the selected model and hardware.

## Command-line reader

`reader_spider.py` can read a single page, crawl a bounded set of pages, or print the page most recently received from the Firefox bridge:

```bash
.venv/bin/python reader_spider.py read https://example.com
.venv/bin/python reader_spider.py crawl https://example.com --max-pages 20 --depth 1 --out reader_results
.venv/bin/python reader_spider.py active
```

Crawling stays on the starting site by default. Use `--any-site` to follow links to other domains. The crawler checks `robots.txt`, applies a delay between requests, limits pages by depth and count, and accepts only public HTTP(S) addresses by default. Local and private-network destinations are blocked by default. For a trusted intranet, `NEXUS_ALLOW_PRIVATE=1` allows private HTTP(S) addresses; use this override only when you understand the network access it enables.

The `read` and `active` commands print their results to the terminal. The `crawl` command writes JSON and Markdown results to the directory passed with `--out`. The `active` command reads the local file at `~/.local/share/nexus-spider/active_page.json`.

## Tests

Run the unit tests from the repository root:

```bash
.venv/bin/python -m unittest discover -s tests -v
```

## Movement preview

The repository includes a PNG preview and an animated GIF. Regenerate them with:

```bash
.venv/bin/python tools/render_gait_preview.py
```

## Project structure

```text
Spider-Summary-Browser/
├── extension/          # Firefox WebExtension
├── native_host/        # Firefox native-messaging host
├── tests/              # Unit tests
├── tools/              # Preview-generation tools
├── LICENSE
├── README.md
├── VERSION.txt
├── requirements.txt
├── install.sh
├── run.sh
├── reader_spider.py    # Standalone page reader and crawler
├── spider.py           # Desktop application
└── spider_kinematics.py
```

## Privacy and network access

Page reading and crawling access the websites you choose; the crawler also checks those sites' `robots.txt` files. The Firefox bridge passes captured page text to a local native host and stores it in `~/.local/share/nexus-spider/active_page.json`. No cloud AI service is required or used by the built-in extractive summary. If you enable a local model, its inference runs through the locally installed backend. The experimental TradingView analysis feature requests market data from Yahoo Finance.

The reader's URL-entry workflow and the standalone crawler reject private and local addresses by default. The embedded web view can still follow links like a regular browser; do not treat it as a network firewall. Review the `NEXUS_ALLOW_PRIVATE` behavior above before enabling intranet access.

## Project status

This is an evolving project. Firefox extension loading is currently manual and temporary, and local-model integration is experimental. Page extraction, summaries, and browser behavior may vary between websites.

## About

Created by **Matin**. Suggestions, bug reports, and contributions are welcome.

## License

This project is licensed under the [MIT License](LICENSE). Unless otherwise noted, the MIT License applies to this project's own code and documentation; third-party materials and dependencies may have separate licenses.
