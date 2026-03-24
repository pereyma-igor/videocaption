from __future__ import annotations

from dataclasses import asdict
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(slots=True)
class WordTiming:
    text: str
    start: float
    end: float
    probability: float = 0.0


@dataclass(slots=True)
class SubtitleSegment:
    text: str
    start: float
    end: float
    words: list[WordTiming] = field(default_factory=list)
    id: str = ""

    def duration(self) -> float:
        return max(0.0, self.end - self.start)


@dataclass(slots=True)
class VideoMetadata:
    path: Path
    width: int
    height: int
    fps: float
    video_codec: str | None
    audio_codec: str | None
    container: str | None
    duration: float
    pixel_format: str | None = None


@dataclass(slots=True)
class SubtitleStyle:
    name: str
    font_family: str
    font_size: int
    primary_color: str
    secondary_color: str
    outline_color: str
    shadow_color: str
    background_color: str
    outline: int
    shadow: int
    bold: bool
    italic: bool
    margin_v: int
    alignment: int
    animation: str
    max_words: int = 6
    min_words: int = 3
    custom_x: float | None = None
    custom_y: float | None = None

    def copy_with(self, **updates) -> "SubtitleStyle":
        payload = asdict(self)
        payload.update(updates)
        return SubtitleStyle(**payload)
