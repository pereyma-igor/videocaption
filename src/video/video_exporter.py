from __future__ import annotations

import re
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path

from src.models import SubtitleSegment, SubtitleStyle, VideoMetadata
from src.subtitles.renderer import write_ass_subtitles
from src.video.video_loader import resolve_binary


def _codec_or_fallback(codec: str | None, fallback: str) -> str:
    codec_map = {
        "h264": "libx264",
        "avc1": "libx264",
        "hevc": "libx265",
        "h265": "libx265",
        "mpeg4": "mpeg4",
        "libx264": "libx264",
        "libx265": "libx265",
    }
    if codec in codec_map:
        return codec_map[codec]
    return fallback


def _ffmpeg_subtitles_filter(ass_path: Path) -> str:
    normalized = ass_path.resolve().as_posix()
    if len(normalized) >= 2 and normalized[1] == ":":
        normalized = normalized[0] + r"\:" + normalized[2:]
    normalized = normalized.replace("'", r"\'")
    return f"subtitles='{normalized}'"


def _run_ffmpeg(command: list[str]) -> None:
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode == 0:
        return
    stderr = (result.stderr or "").strip()
    stdout = (result.stdout or "").strip()
    details = stderr or stdout or f"ffmpeg exited with code {result.returncode}"
    raise RuntimeError(details)


def _run_ffmpeg_with_progress(
    command: list[str],
    duration_seconds: float,
    progress_callback: Callable[[int], None] | None = None,
) -> None:
    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    output_lines: list[str] = []
    out_time_pattern = re.compile(r"out_time_ms=(\d+)")

    assert process.stdout is not None
    for line in process.stdout:
        output_lines.append(line)
        match = out_time_pattern.search(line.strip())
        if not match or not progress_callback or duration_seconds <= 0:
            continue
        out_time_ms = int(match.group(1))
        seconds = out_time_ms / 1_000_000
        percent = max(0, min(100, int(seconds / duration_seconds * 100)))
        progress_callback(percent)

    return_code = process.wait()
    if progress_callback:
        progress_callback(100 if return_code == 0 else 0)
    if return_code == 0:
        return

    details = "".join(output_lines).strip() or f"ffmpeg exited with code {return_code}"
    raise RuntimeError(details)


def _cleanup_partial_output(output_path: Path) -> None:
    try:
        if output_path.exists() and output_path.stat().st_size == 0:
            output_path.unlink()
    except OSError:
        pass


def export_video_with_subtitles(
    input_path: str | Path,
    output_path: str | Path,
    metadata: VideoMetadata,
    segments: list[SubtitleSegment],
    style: SubtitleStyle,
    progress_callback: Callable[[int], None] | None = None,
) -> Path:
    input_path = Path(input_path)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="videocaption-export-") as tmp_dir:
        ass_path = Path(tmp_dir) / "captions.ass"
        write_ass_subtitles(ass_path, segments, style, metadata.width, metadata.height)

        subtitles_filter = _ffmpeg_subtitles_filter(ass_path)
        command = [
            resolve_binary("ffmpeg"),
            "-y",
            "-progress",
            "pipe:2",
            "-nostats",
            "-loglevel",
            "error",
            "-i",
            str(input_path),
            "-vf",
            subtitles_filter,
            "-r",
            f"{metadata.fps:.03f}",
            "-c:v",
            _codec_or_fallback(metadata.video_codec, "libx264"),
            "-c:a",
            metadata.audio_codec or "aac",
            str(output_path),
        ]

        try:
            if progress_callback:
                _run_ffmpeg_with_progress(command, metadata.duration, progress_callback)
            else:
                _run_ffmpeg(command)
        except RuntimeError as first_error:
            fallback_command = [
                resolve_binary("ffmpeg"),
                "-y",
                "-progress",
                "pipe:2",
                "-nostats",
                "-loglevel",
                "error",
                "-i",
                str(input_path),
                "-vf",
                subtitles_filter,
                "-r",
                f"{metadata.fps:.03f}",
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "18",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                str(output_path),
            ]
            try:
                if progress_callback:
                    _run_ffmpeg_with_progress(fallback_command, metadata.duration, progress_callback)
                else:
                    _run_ffmpeg(fallback_command)
            except RuntimeError as fallback_error:
                _cleanup_partial_output(output_path)
                raise RuntimeError(
                    f"Primary export failed:\n{first_error}\n\nFallback export failed:\n{fallback_error}"
                ) from fallback_error

    return output_path
