---
title: ClipAI
emoji: 🎬
colorFrom: purple
colorTo: pink
sdk: docker
app_port: 7860
pinned: false
---

# ClipAI

A free YouTube clipper for videos you own or have permission to edit. It creates a vertical 9:16 MP4 with automatically generated, burned-in captions. Clips are limited to 3 minutes.

## Requirements

- Python 3.10+
- FFmpeg with `libx264` and the `ass` subtitle filter enabled

## Run

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

Open [http://127.0.0.1:4173](http://127.0.0.1:4173). The first clip downloads the free Whisper `base` speech model for captioning. Locally, generated MP4s are saved in `clipai-output/`.

## Hugging Face Spaces

Create a **private Docker Space** with CPU Basic hardware to keep the app for personal use. Upload `app.py`, `index.html`, `requirements.txt`, this README, and the Dockerfile. The Space may need several minutes to build and to download the speech model on its first clip.

Use only videos you own or have permission to edit, and follow YouTube's terms.
