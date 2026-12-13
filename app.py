#!/usr/bin/env python3
"""Local YouTube clipper for videos the user owns or has permission to use."""

import json
import math
import os
import re
import subprocess
import sys
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
OUTPUT_DIR = ROOT / "clipai-output"
OUTPUT_DIR.mkdir(exist_ok=True)
MAX_CLIP_SECONDS = 180
MAX_REQUEST_BYTES = 16_384
JOBS = {}
JOBS_LOCK = threading.Lock()
ACTIVE_JOB_ID = None


class ClipError(Exception):
    pass


def run(command, timeout=900):
    result = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        message = result.stderr.strip().splitlines()
        raise ClipError(message[-1] if message else "A video-processing command failed.")
    return result.stdout


def validate_youtube_url(value):
    parsed = urlparse(value)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in ("http", "https") or not (
        host == "youtu.be"
        or host.endswith(".youtube.com")
        or host == "youtube.com"
        or host.endswith(".youtube-nocookie.com")
    ):
        raise ClipError("Enter a valid YouTube video URL.")
    return value


def ass_timestamp(seconds):
    hours = int(seconds // 3600)
    minutes = int(seconds % 3600 // 60)
    secs = seconds % 60
    return f"{hours}:{minutes:02}:{secs:05.2f}"


def write_ass(segments, path):
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,62,&H00FFFFFF,&H000000FF,&H00141414,&H80000000,-1,0,0,0,100,100,0,0,1,4,1,2,70,70,190,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    with path.open("w", encoding="utf-8") as file:
        file.write(header)
        for segment in segments:
            text = re.sub(r"\s+", " ", segment.text).strip()
            if not text:
                continue
            text = text.replace("\\", r"\\").replace("{", r"\{").replace("}", r"\}")
            file.write(
                f"Dialogue: 0,{ass_timestamp(segment.start)},{ass_timestamp(segment.end)},"
                f"Default,,0,0,0,,{text}\n"
            )


def process_job(job_id, url, start, duration):
    work_dir = OUTPUT_DIR / job_id

    def update(status, **extra):
        with JOBS_LOCK:
            JOBS[job_id].update(status=status, **extra)

    try:
        work_dir.mkdir()
        try:
            from yt_dlp import YoutubeDL, download_range_func
        except ImportError as exc:
            raise ClipError("YouTube downloading needs yt-dlp. Install dependencies with: python3 -m pip install -r requirements.txt") from exc

        update("Checking YouTube video details")
        with YoutubeDL({"quiet": True, "no_warnings": True, "noplaylist": True}) as ydl:
            info = ydl.extract_info(url, download=False)
        video_duration = info.get("duration")
        if not isinstance(video_duration, (int, float)) or not math.isfinite(video_duration):
            raise ClipError("Could not read the video's duration.")
        if start >= video_duration:
            raise ClipError("Start time must be before the end of the video.")
        actual_duration = min(duration, MAX_CLIP_SECONDS, video_duration - start)
        if actual_duration < 1:
            raise ClipError("The selected clip is too short.")

        update("Downloading selected video segment")
        output_template = str(work_dir / "source.%(ext)s")
        with YoutubeDL({
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "format": "bestvideo*+bestaudio/best",
            "download_ranges": download_range_func(None, [(start, start + actual_duration)]),
            "force_keyframes_at_cuts": True,
            "outtmpl": output_template,
            "merge_output_format": "mp4",
        }) as ydl:
            ydl.download([url])
        sources = [path for path in work_dir.glob("source.*") if path.suffix.lower() in (".mp4", ".mkv", ".webm", ".mov")]
        if not sources:
            raise ClipError("The video segment could not be downloaded.")
        source = sources[0]

        update("Generating automatic captions (first run may download a speech model)")
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise ClipError("Captioning needs faster-whisper. Install dependencies with: python3 -m pip install -r requirements.txt") from exc
        model = WhisperModel("base", device="cpu", compute_type="int8")
        segments, _ = model.transcribe(str(source), beam_size=5, vad_filter=True)
        caption_segments = list(segments)
        if not any(segment.text.strip() for segment in caption_segments):
            raise ClipError("No speech was detected to caption in this segment.")
        caption_file = work_dir / "captions.ass"
        write_ass(caption_segments, caption_file)

        update("Rendering vertical short with captions")
        video_file = work_dir / "short.mp4"
        filters = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,ass=" + str(caption_file)
        run([
            "ffmpeg", "-y", "-i", str(source), "-t", str(actual_duration),
            "-vf", filters, "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "23", "-c:a", "aac", "-b:a", "128k",
            "-movflags", "+faststart", str(video_file),
        ])
        update(
            "Complete",
            title=info.get("title") or "Your YouTube clip",
            duration=round(actual_duration),
            video=f"/downloads/{job_id}",
            error=None,
        )
    except Exception as exc:
        update("Failed", error=str(exc) or exc.__class__.__name__)
    finally:
        global ACTIVE_JOB_ID
        with JOBS_LOCK:
            if ACTIVE_JOB_ID == job_id:
                ACTIVE_JOB_ID = None


class Handler(BaseHTTPRequestHandler):
    def send_json(self, status_code, body):
        payload = json.dumps(body).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        if self.path == "/":
            page = (ROOT / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(page)))
            self.end_headers()
            self.wfile.write(page)
            return
        match = re.fullmatch(r"/api/jobs/([a-f0-9]{32})", self.path)
        if match:
            with JOBS_LOCK:
                job = JOBS.get(match.group(1))
            if not job:
                self.send_json(404, {"error": "Job not found."})
            else:
                self.send_json(200, job)
            return
        match = re.fullmatch(r"/downloads/([a-f0-9]{32})", self.path)
        if match:
            video = OUTPUT_DIR / match.group(1) / "short.mp4"
            if not video.is_file():
                self.send_json(404, {"error": "Video is not ready."})
                return
            self.send_response(200)
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Content-Disposition", 'attachment; filename="youtube-short.mp4"')
            self.send_header("Content-Length", str(video.stat().st_size))
            self.end_headers()
            with video.open("rb") as file:
                while chunk := file.read(1024 * 1024):
                    self.wfile.write(chunk)
            return
        self.send_error(404)

    def do_POST(self):
        global ACTIVE_JOB_ID
        if self.path != "/api/jobs":
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > MAX_REQUEST_BYTES:
                raise ClipError("Invalid request size.")
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ClipError("Invalid request.")
            url = validate_youtube_url(str(data.get("url", "")).strip())
            start = float(data.get("start", 0))
            duration = float(data.get("duration", MAX_CLIP_SECONDS))
            if not (math.isfinite(start) and math.isfinite(duration) and start >= 0 and 1 <= duration <= MAX_CLIP_SECONDS):
                raise ClipError("Start time must be zero or more, and clip length must be 1–180 seconds.")
        except (ValueError, TypeError, json.JSONDecodeError, ClipError) as exc:
            self.send_json(400, {"error": str(exc)})
            return

        job_id = uuid.uuid4().hex
        with JOBS_LOCK:
            if ACTIVE_JOB_ID is not None:
                self.send_json(429, {"error": "A clip is already processing. Please wait for it to finish."})
                return
            JOBS[job_id] = {"status": "Queued"}
            ACTIVE_JOB_ID = job_id
        try:
            threading.Thread(target=process_job, args=(job_id, url, start, duration), daemon=True).start()
        except RuntimeError as exc:
            with JOBS_LOCK:
                JOBS.pop(job_id, None)
                ACTIVE_JOB_ID = None
            self.send_json(500, {"error": f"Could not start video processing: {exc}"})
            return
        self.send_json(202, {"id": job_id})

    def log_message(self, _format, *_args):
        return


if __name__ == "__main__":
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "4173"))
    print(f"ClipAI is running on {host}:{port}")
    ThreadingHTTPServer((host, port), Handler).serve_forever()
