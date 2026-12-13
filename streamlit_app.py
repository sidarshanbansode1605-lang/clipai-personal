import math
import threading
import time
import uuid
from pathlib import Path

import streamlit as st

import app as clipper


st.set_page_config(page_title="ClipAI", page_icon="🎬", layout="centered")
st.title("ClipAI")
st.caption("Create a vertical YouTube Short up to 3 minutes with automatic captions.")
st.info("This app is public, so anyone with its link can use it. Only process videos you own or have permission to edit.")

with st.form("create_clip"):
    video_url = st.text_input("YouTube video link", placeholder="Paste a YouTube URL")
    start_seconds = st.number_input("Start time (seconds)", min_value=0, value=0, step=1)
    clip_seconds = st.slider("Clip length (seconds)", min_value=1, max_value=180, value=60)
    submitted = st.form_submit_button("Create short", type="primary", use_container_width=True)

if submitted:
    try:
        clean_url = clipper.validate_youtube_url(video_url.strip())
        start = float(start_seconds)
        duration = float(clip_seconds)
        if not (math.isfinite(start) and math.isfinite(duration) and start >= 0 and 1 <= duration <= clipper.MAX_CLIP_SECONDS):
            raise clipper.ClipError("Start time must be zero or more, and clip length must be 1–180 seconds.")
    except (ValueError, TypeError, clipper.ClipError) as exc:
        st.error(str(exc))
    else:
        job_id = uuid.uuid4().hex
        with clipper.JOBS_LOCK:
            if clipper.ACTIVE_JOB_ID is not None:
                st.error("A clip is already processing. Please wait for it to finish.")
                st.stop()
            clipper.JOBS[job_id] = {"status": "Queued"}
            clipper.ACTIVE_JOB_ID = job_id

        try:
            threading.Thread(
                target=clipper.process_job,
                args=(job_id, clean_url, start, duration),
                daemon=True,
            ).start()
        except RuntimeError as exc:
            with clipper.JOBS_LOCK:
                clipper.JOBS.pop(job_id, None)
                clipper.ACTIVE_JOB_ID = None
            st.error(f"Could not start video processing: {exc}")
            st.stop()

        status_area = st.empty()
        progress = st.progress(0)
        stages = {
            "Queued": 0.02,
            "Checking YouTube video details": 0.1,
            "Downloading selected video segment": 0.25,
            "Generating automatic captions (first run may download a speech model)": 0.55,
            "Rendering vertical short with captions": 0.85,
        }
        while True:
            with clipper.JOBS_LOCK:
                job = clipper.JOBS[job_id].copy()
            if job.get("error"):
                status_area.error(job["error"])
                break
            if job["status"] == "Complete":
                progress.progress(1.0)
                status_area.success(f"Ready — {job['duration']} seconds · {job['title']}")
                video_path = Path(clipper.OUTPUT_DIR) / job_id / "short.mp4"
                st.video(str(video_path))
                st.download_button(
                    "Download MP4",
                    data=video_path.read_bytes(),
                    file_name="youtube-short.mp4",
                    mime="video/mp4",
                    use_container_width=True,
                )
                break
            status_area.info(job["status"])
            progress.progress(stages.get(job["status"], 0.1))
            time.sleep(2)
