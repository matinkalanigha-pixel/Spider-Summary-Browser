# 🕷️ Spider Summary Browser

A small desktop spider that reads web pages.

Spider Summary Browser is a desktop project based on **NEXUS-SPIDER v0.39**. It combines an animated spider with webpage reading and text summarization features.

The goal is simple: build a small desktop companion that can explore webpage content while moving around the screen like a spider.

![Spider Gait Preview](GAIT-PREVIEW-v0.39.png)

## ✨ Features

- 🕷️ Animated spider with eight articulated legs.
- 🦿 Mechanical leg movement and inverse kinematics.
- 🧭 Body movement while scanning webpage content.
- 📖 Webpage text extraction.
- 🎯 Selection of nearby text targets.
- 📝 Extractive text summarization.
- 🌐 Firefox integration.
- 🔒 Local-first processing.
- 🔍 Bounded webpage crawling.

### Experimental AI Integration

The project may support connecting to a locally installed language model for additional text-processing capabilities.

This integration is optional and should be considered experimental until fully tested. The core project should not require a separate AI model to run its basic features.

## 🛠️ Technology

The project uses technologies including:

- Python
- PySide6
- Qt WebEngine
- JavaScript
- Firefox WebExtensions
- HTML and CSS

## 📦 Installation

### 1. Clone the repository

```bash
git clone https://github.com/matinkalanigha-pixel/Spider-Summary-Browser.git
```

### 2. Enter the project directory

```bash
cd Spider-Summary-Browser
```

### 3. Install dependencies

```bash
bash install.sh
```

### 4. Run the application

```bash
bash run.sh
```

## 🦊 Firefox Integration

If Firefox extension integration is required:

1. Open Firefox.
2. Navigate to:

   `about:debugging#/runtime/this-firefox`

3. Select **Load Temporary Add-on**.
4. Choose `extension/manifest.json` from the project directory.

Note: Temporary Firefox extensions may need to be loaded again after restarting Firefox.

## 🧪 Tests

Run the test suite with:

```bash
.venv/bin/python -m unittest discover -s tests -v
```

## 🖼️ Movement Preview

A gait preview is included in the repository:

![Spider Gait Cycle](GAIT-CYCLE-v0.39.gif)

To regenerate the preview:

```bash
.venv/bin/python tools/render_gait_preview.py
```

## 📁 Project Structure

```text
Spider-Summary-Browser/
├── extension/
├── native/
├── tests/
├── tools/
├── README.md
├── VERSION.txt
├── requirements.txt
├── install.sh
├── run.sh
├── spider.py
├── spider_kinematics.py
└── reader_spider.py
```

## 🔐 Privacy

The project is designed around local processing.

Webpage access and crawling should respect the application's configured restrictions. Review the project settings before enabling access to private or local network destinations.

## 🚧 Project Status

Spider Summary Browser is an evolving project.

The main focus is improving:

- Natural spider movement.
- Webpage reading and text extraction.
- Summarization quality.
- Firefox integration.
- Application stability.

Some integrations and experimental features may require further testing.

## 👨‍💻 About the Developer

Hi, I'm **Matin**.

I build software projects involving programming, artificial intelligence, automation, and robotics.

GitHub: [matinkalanigha-pixel](https://github.com/matinkalanigha-pixel)

## 🤝 Contributions

Suggestions, bug reports, and improvements are welcome.

If you find a problem or have an idea, feel free to open an issue or submit a pull request.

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
