# VideoCaption

Desktop application for automatic generation, editing, previewing, and exporting kinetic subtitles for short-form videos.

## Features

- Automatic speech recognition with `faster-whisper`
- Ukrainian-first transcription with word timestamps
- Subtitle chunking into readable 3-6 word segments
- Editable caption timeline
- Selectable subtitle styles from JSON presets
- Live preview overlay in the desktop player
- FFmpeg-based export that preserves input format and tries to preserve codec
- ASS subtitle generation with karaoke/highlight animation support

## Requirements

- Python 3.11+
- FFmpeg and FFprobe available in `PATH`
- Optional NVIDIA GPU for faster Whisper inference

## Installation

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Install FFmpeg if it is not already present:

- Windows: install from the official FFmpeg builds and add `ffmpeg.exe` and `ffprobe.exe` to `PATH`

## Run

```bash
python app.py
```

## Build EXE

```powershell
.\build_exe.ps1
```

Output:

```text
dist\VideoCaption\VideoCaption.exe
```

Notes:

- FFmpeg still needs to be available on the target machine, or `FFMPEG_HOME` should point to the FFmpeg folder.
- The first transcription run may still download the Whisper model unless it is already cached.

## Notes

- The initial implementation uses ASS subtitle rendering through FFmpeg for speed and reliability.
- Kinetic effects are implemented with karaoke timing and simple ASS transforms.
- If the exact input codec cannot be reused, export falls back to H.264 video and AAC audio.

## Project Structure

```text
/src
    /speech
        transcription.py
    /subtitles
        segmentation.py
        styling.py
        renderer.py
    /video
        video_loader.py
        video_exporter.py
    models.py
/ui
    main_window.py
    subtitle_editor.py
/styles
    tiktok_style.json
    minimal_style.json
    highlighted_words.json
    word_by_word.json
/app.py
```
