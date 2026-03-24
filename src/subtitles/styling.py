from __future__ import annotations

import json
from pathlib import Path

from src.models import SubtitleStyle


def _root_dir() -> Path:
    return Path(__file__).resolve().parents[2]


def styles_dir() -> Path:
    return _root_dir() / "styles"


def load_style(style_path: str | Path) -> SubtitleStyle:
    data = json.loads(Path(style_path).read_text(encoding="utf-8"))
    return SubtitleStyle(**data)


def load_builtin_styles() -> dict[str, SubtitleStyle]:
    styles: dict[str, SubtitleStyle] = {}
    for json_file in styles_dir().glob("*.json"):
        style = load_style(json_file)
        styles[style.name] = style
    return dict(sorted(styles.items()))


def with_position(style: SubtitleStyle, position: str, custom_x: float | None = None, custom_y: float | None = None) -> SubtitleStyle:
    alignment_map = {
        "top": 8,
        "center": 5,
        "bottom": 2,
        "custom": 8,
    }
    return style.copy_with(
        alignment=alignment_map.get(position, style.alignment),
        custom_x=custom_x,
        custom_y=custom_y,
    )
