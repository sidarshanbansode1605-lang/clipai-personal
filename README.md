# ClipAI

ClipAI creates vertical 9:16 MP4 shorts up to 180 seconds long, with automatically generated captions. Only use videos you own or have permission to edit.

## Run locally

Install Python 3.10+, FFmpeg, and the dependencies:

```sh
python -m pip install -r requirements.txt
streamlit run streamlit_app.py
```

The first clip downloads the free Whisper `base` speech model. Clips are saved in `clipai-output/`.

## Free hosted version

This app can run on Streamlit Community Cloud's free tier. The app and source must be public; anyone can open the app and submit a clip. Free apps can sleep when idle and have limited processing resources. YouTube may also limit automated video access.

Deploy `streamlit_app.py` from this repository at [share.streamlit.io](https://share.streamlit.io). The first run may take a few minutes while dependencies and the speech model are installed.
