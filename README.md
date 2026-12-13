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

Create a **public Docker Space** with free CPU Basic hardware. The app and its source will be visible to everyone on the Space; the GitHub repository remains private. In the GitHub repository's **Settings → Secrets and variables → Actions**, add:

- Repository secret `HF_TOKEN`: a Hugging Face token with write access to the Space. Keep it secret; never commit or send it in chat.
- Repository variable `HF_SPACE`: your Space ID in `username/space-name` format.

Then run the **Deploy ClipAI Space** workflow from the repository's **Actions** tab. Later pushes to `main` deploy automatically. The Space may need several minutes to build and to download the speech model on its first clip.

Use only videos you own or have permission to edit, and follow YouTube's terms.
