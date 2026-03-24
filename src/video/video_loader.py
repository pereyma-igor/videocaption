from __future__ import annotations

import json
import os
import subprocess
from functools import lru_cache
from pathlib import Path
from shutil import which

from src.models import VideoMetadata


@lru_cache(maxsize=None)
def resolve_binary(name: str) -> str:
    direct = which(name)
    if direct:
        return direct

    candidates = [
        Path(r"G:\YouTube\ffmpeg\bin") / f"{name}.exe",
        Path.home() / "AppData" / "Local" / "Microsoft" / "WinGet" / "Links" / f"{name}.exe",
        Path.home()
        / "AppData"
        / "Local"
        / "Microsoft"
        / "WinGet"
        / "Packages"
        / "Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe"
        / "ffmpeg-8.1-full_build"
        / "bin"
        / f"{name}.exe",
        Path(r"C:\ffmpeg\bin") / f"{name}.exe",
    ]

    ffmpeg_home = os.environ.get("FFMPEG_HOME")
    if ffmpeg_home:
        candidates.insert(0, Path(ffmpeg_home) / f"{name}.exe")
        candidates.insert(0, Path(ffmpeg_home) / "bin" / f"{name}.exe")

    for candidate in candidates:
        if candidate.exists():
            return str(candidate)

    raise FileNotFoundError(
        f"Unable to find '{name}'. Add FFmpeg to PATH or set FFMPEG_HOME to the FFmpeg folder."
    )


def _run_command(command: list[str]) -> subprocess.CompletedProcess[str]:
    command = command.copy()
    command[0] = resolve_binary(command[0])
    return subprocess.run(command, capture_output=True, text=True, check=True)


def probe_video(video_path: str | Path) -> VideoMetadata:
    video_path = Path(video_path)
    result = _run_command(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_streams",
            "-show_format",
            "-of",
            "json",
            str(video_path),
        ]
    )
    data = json.loads(result.stdout)
    video_stream = next(stream for stream in data["streams"] if stream.get("codec_type") == "video")
    audio_stream = next((stream for stream in data["streams"] if stream.get("codec_type") == "audio"), None)
    fps_num, fps_den = (video_stream.get("avg_frame_rate") or "0/1").split("/")
    fps = float(fps_num) / max(1.0, float(fps_den))

    return VideoMetadata(
        path=video_path,
        width=int(video_stream["width"]),
        height=int(video_stream["height"]),
        fps=fps,
        video_codec=video_stream.get("codec_name"),
        audio_codec=audio_stream.get("codec_name") if audio_stream else None,
        container=data.get("format", {}).get("format_name"),
        duration=float(data.get("format", {}).get("duration") or 0.0),
        pixel_format=video_stream.get("pix_fmt"),
    )


def extract_audio_track(video_path: str | Path, output_audio_path: str | Path) -> Path:
    video_path = Path(video_path)
    output_audio_path = Path(output_audio_path)
    output_audio_path.parent.mkdir(parents=True, exist_ok=True)
    _run_command(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(video_path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-c:a",
            "pcm_s16le",
            str(output_audio_path),
        ]
    )
    return output_audio_path
