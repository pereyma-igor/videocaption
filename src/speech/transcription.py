from __future__ import annotations

import json
import os
import tempfile
import uuid
from pathlib import Path

from faster_whisper import WhisperModel

from src.models import WordTiming
from src.video.video_loader import extract_audio_track


class TranscriptionService:
    def __init__(self, model_size: str = "small", device: str = "cpu", compute_type: str = "int8"):
        self.model_size = model_size
        self.device = os.environ.get("WHISPER_DEVICE", device)
        self.compute_type = os.environ.get("WHISPER_COMPUTE_TYPE", compute_type)
        self._model: WhisperModel | None = None

    @property
    def model(self) -> WhisperModel:
        if self._model is None:
            self._model = WhisperModel(
                self.model_size,
                device=self.device,
                compute_type=self.compute_type,
            )
        return self._model

    def transcribe_video(self, video_path: str | Path, language: str = "uk") -> list[WordTiming]:
        video_path = Path(video_path)
        with tempfile.TemporaryDirectory(prefix="videocaption-audio-") as tmp_dir:
            audio_path = Path(tmp_dir) / "audio.wav"
            extract_audio_track(video_path, audio_path)
            return self.transcribe_audio(audio_path, language=language)

    def transcribe_audio(self, audio_path: str | Path, language: str = "uk") -> list[WordTiming]:
        segments = None
        last_error: Exception | None = None

        attempts = [
            (self.device, self.compute_type),
            ("cpu", "int8"),
            ("cpu", "float32"),
        ]

        for attempt_device, attempt_compute in attempts:
            try:
                if self._model is None or attempt_device != self.device or attempt_compute != self.compute_type:
                    self._model = WhisperModel(
                        self.model_size,
                        device=attempt_device,
                        compute_type=attempt_compute,
                    )
                segments, _ = self._model.transcribe(
                    str(audio_path),
                    language=language,
                    vad_filter=True,
                    beam_size=5,
                    word_timestamps=True,
                    condition_on_previous_text=False,
                )
                break
            except Exception as exc:
                last_error = exc
                segments = None
                continue

        if segments is None:
            raise RuntimeError(f"Whisper transcription failed: {last_error}") from last_error

        words: list[WordTiming] = []
        for segment in segments:
            for word in segment.words or []:
                token = (word.word or "").strip()
                if not token:
                    continue
                words.append(
                    WordTiming(
                        text=token,
                        start=float(word.start),
                        end=float(word.end),
                        probability=float(getattr(word, "probability", 0.0) or 0.0),
                    )
                )

        return words


def word_timings_to_json(words: list[WordTiming]) -> str:
    return json.dumps(
        [
            {
                "text": word.text,
                "start": word.start,
                "end": word.end,
                "probability": word.probability,
            }
            for word in words
        ],
        ensure_ascii=False,
    )


def word_timings_from_json(payload: str) -> list[WordTiming]:
    data = json.loads(payload)
    return [
        WordTiming(
            text=item["text"],
            start=float(item["start"]),
            end=float(item["end"]),
            probability=float(item.get("probability", 0.0)),
        )
        for item in data
    ]


def temp_transcription_output_path() -> Path:
    return Path(tempfile.gettempdir()) / f"videocaption-transcription-{uuid.uuid4()}.json"
