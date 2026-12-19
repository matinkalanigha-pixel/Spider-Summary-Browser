# 🕷️ Spider Summary Browser

### A small desktop spider that reads web pages.

Spider Summary Browser is a desktop web-reading project built with Python. It uses a small animated mechanical spider to scan webpage content, collect relevant text, and create readable summaries.

The project is currently based on **NEXUS-SPIDER v0.39**.

The main idea is simple: instead of just displaying extracted text, I wanted to make the reading process visual, with a spider that actually moves across the page.

\<p align="center">   \<img src="GAIT-CYCLE-v0.39.gif" alt="Spider walking animation" width="520"> \</p>

\<p align="center">
&#x20; \<img src="GAIT-PREVIEW-v0.39.png" alt="Spider movement preview" width="520">
\</p>

---

## ✨ Features

- 🕷️ Animated mechanical spider with eight articulated legs.
- 🦿 Leg movement based on inverse kinematics.
- 🚶 Body movement while scanning the page.
- 📝 Webpage text extraction and filtering.
- 🔎 Selection of nearby text targets during scanning.
- 📄 Extractive summaries without requiring an AI model.
- 🧠 Optional local AI model for summary refinement.
- 🦊 Firefox extension integration.
- 🔒 Local processing for the desktop application and optional local model.
- 🌐 Bounded webpage crawling with restrictions on non-public destinations by default.

## 🛠️ Built With

- Python 3.10+
- PySide6
- Qt WebEngine
- JavaScript
- Firefox WebExtensions
- HTML and CSS

## 📋 Requirements

Before installing, make sure you have:

- A Linux desktop environment.
- Python 3.10 or newer.
- pip and venv support.
- An internet connection for installing dependencies and accessing public websites.

Firefox is optional. It is only needed if you want to use the browser extension bridge.

## 🚀 Installation

Clone the repository:

```bash
git clone https://github.com/matinkalanigha-pixel/Spider-Summary-Browser.git
```

Enter the project directory:

```bash
cd Spider-Summary-Browser
```

Make the scripts executable:

```bash
chmod +x install.sh run.sh
```

Run the installer:

```bash
./install.sh
```

Start the application:

```bash
./run.sh
```

The installer creates a local Python virtual environment, installs the required dependencies, and registers the Firefox native-messaging host.

## 🦊 Firefox Integration

The Firefox extension can send the active webpage and its readable text to the desktop application.

To load the extension:

1. Open Firefox.

2. Enter this address:

   `about:debugging#/runtime/this-firefox`

3. Click **Load Temporary Add-on**.

4. Select `extension/manifest.json`.

5. Open a normal website tab and use the extension.

**Note:** Firefox temporary add-ons need to be loaded again after restarting Firefox.

You can also open and read URLs directly from the desktop application without using the extension.

## 🧠 Optional Local AI Model

A local AI model is optional.

Without a model, the application can still extract webpage text and generate an extractive summary.

For model-based summary refinement, set the `NEXUS_LOCAL_MODEL` environment variable.

It can point to either:

- A local GGUF model file. This requires `llama-cpp-python` in the project virtual environment.
- A local Hugging Face model directory. This requires `transformers` and `torch`.

Example:

```bash
export NEXUS_LOCAL_MODEL="/absolute/path/to/model.gguf"
./run.sh
```

Large model files should be kept outside the project directory.

The project does not require a cloud AI API for its normal reading and summarization workflow.

## 🧪 Running Tests

Run the test suite with:

```bash
.venv/bin/python -m unittest discover -s tests -v
```

The current tests cover:

- Eight-leg reach and articulation geometry.
- Left/right mirroring.
- Front/rear stance.
- HTML text extraction.
- Navigation-container filtering.

The automated tests cover selected parts of the project. A separate check on the target desktop is still needed for the live GUI and animation.

## 🎞️ Regenerating Movement Previews

The movement preview can be regenerated with:

```bash
.venv/bin/python tools/render_gait_preview.py
```

## 📁 Project Structure

```text
Spider-Summary-Browser/
│
├── extension/
│   ├── background.js
│   ├── content.js
│   └── manifest.json
│
├── native_host/
│   └── host.py
│
├── tests/
│   ├── test_reader_spider.py
│   └── test_spider_kinematics.py
│
├── tools/
│   └── render_gait_preview.py
│
├── spider.py
├── spider_kinematics.py
├── reader_spider.py
│
├── install.sh
├── run.sh
├── requirements.txt
│
├── GAIT-CYCLE-v0.39.gif
└── GAIT-PREVIEW-v0.39.png
```

## 🔐 Privacy and Network Notes

The desktop application and optional local model can run locally.

However, opening public websites, installing Python packages, and using optional online chart-data sources require network access.

The crawler rejects non-public destinations by default.

The `NEXUS_ALLOW_PRIVATE=1` environment variable explicitly enables access to trusted private or local HTTP(S) destinations. Leave it unset for normal public-web use.

## 📌 Current Status

This repository contains the v0.39 project files.

Some parts, such as the spider's movement geometry and webpage extraction, have automated tests. The live desktop interface and browser integration should still be checked on the machine where the project is installed.

There is still room to improve the animation, reading behavior, and overall user experience.

## 👨‍💻 About the Developer

Hi, I'm **Matin**.

I'm an independent developer interested in Python, C/C++, Linux, and building small AI-related tools.

Spider Summary Browser started as an experiment with a simple idea: what if a web reader could be represented by a little mechanical spider that walks through the page?

This project is one step in exploring that idea.

- GitHub: [@matinkalanigha-pixel](https://github.com/matinkalanigha-pixel)

## 🤝 Contributions

Suggestions, bug reports, and improvements are welcome.

If you find a problem or have an idea for improving the project, feel free to open an issue or submit a pull request.

## 📜 License

This project is licensed under the **Creative Commons Attribution 4.0 International (CC BY 4.0)** license.

You are free to use, modify, and share this project, including for commercial purposes, provided that you:

- Give appropriate credit to the original author (**Matin**).
- Include a link to the original repository.
- Clearly indicate if any changes were made.
- Do not imply that the original author endorses your version.

**Original source:**  
https://github.com/matinkalanigha-pixel/Spider-Summary-Browser

**Author:** Matin

License details: https://creativecommons.org/licenses/by/4.0/
