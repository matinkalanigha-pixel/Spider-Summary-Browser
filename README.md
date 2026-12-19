# NEXUS-SPIDER v0.39 — Local Web Reader and Animated Spider

NEXUS-SPIDER is a desktop web-reading companion. It displays a compact eight-legged mechanical spider over a web page, scans visible text, collects selected words and figures, and creates a readable summary.

The application uses a local Qt WebEngine browser and an optional local language model. It does not require a cloud AI API. Normal website access and the optional TradingView/Yahoo Finance chart-data feature do use the network.

## Highlights

- Compact black chassis with a red central sensor.
- Eight articulated legs with reachable inverse-kinematics targets.
- Alternating diagonal gait groups with a rear-to-front stepping stagger.
- The body visibly advances down the viewport during a scan instead of remaining pinned to one screen position.
- Nearby text targets are assigned to available legs by distance and importance.
- Firefox bridge captures the active page and sends readable page text to the local desktop app.
- Extractive summaries work without an AI model.
- Optional local-model refinement through a local GGUF file or local Hugging Face model directory.
- Page crawling respects `robots.txt` and rejects non-public destinations by default.

## Requirements

- Linux desktop
- Python 3.10 or newer
- Firefox (optional, for the browser extension bridge)
- Internet access for opening public websites and installing Python packages
- PySide6 with QtWebEngine, and `requests`

## Install and run

```bash
chmod +x install.sh run.sh
./install.sh
./run.sh
```

The installer creates a project-local `.venv`, installs the Python dependencies, and registers the Firefox native-messaging host.

### Enable the Firefox bridge

1. Open `about:debugging#/runtime/this-firefox` in Firefox.
2. Select **Load Temporary Add-on**.
3. Choose `extension/manifest.json`.
4. Open or switch to a normal website tab.

The temporary extension must be loaded again after Firefox restarts. The app can also open and read URLs directly without the extension.

## Optional local AI summary

Without a model, NEXUS-SPIDER creates an extractive summary locally.

To enable model-based refinement, set `NEXUS_LOCAL_MODEL` to either:
- A local `.gguf` model file (requires `llama-cpp-python` in the project virtual environment), or
- A local Hugging Face model directory (requires `transformers` and `torch`).

Example:

```bash
export NEXUS_LOCAL_MODEL="/absolute/path/to/model.gguf"
./run.sh
```

No cloud model provider is used. Keep large model files outside this project directory.

## Tests

Run all tests:

```bash
.venv/bin/python -m unittest discover -s tests -v
```

The test suite covers:
- Eight-leg reach and articulation geometry.
- Left/right mirroring and front/rear stance.
- HTML extraction, including navigation-container filtering.

The pure-Python tests do not require PySide6. A live GUI and animation check still needs to be performed on the target desktop.

## Regenerate gait previews

```bash
.venv/bin/python tools/render_gait_preview.py
```

## Project layout

```text
NEXUS-SPIDER/
├── extension/          Firefox extension
├── native_host/        Firefox native-messaging host
├── tests/              Geometry and page-extraction tests
├── tools/              Gait preview renderer
├── reader_spider.py    Page reader and bounded crawler
├── spider.py           Qt desktop application and animation
├── spider_kinematics.py
├── install.sh
├── run.sh
└── requirements.txt
```

## Notes

- `NEXUS_ALLOW_PRIVATE=1` explicitly enables reading trusted intranet or local HTTP(S) sites. Leave it unset for public-web use.
- The Firefox add-on is loaded temporarily through Firefox developer tools; it is not distributed through the Add-ons store.
- The gait preview images are generated previews, not recordings of the live Qt application.
