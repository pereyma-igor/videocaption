from __future__ import annotations

from pathlib import Path

from src.models import SubtitleSegment, SubtitleStyle


def _ass_timestamp(seconds: float) -> str:
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = seconds % 60
    return f"{hours}:{minutes:02d}:{secs:05.2f}"


def _ass_color(hex_color: str) -> str:
    value = hex_color.strip().lstrip("#")
    if len(value) == 6:
        rr, gg, bb = value[0:2], value[2:4], value[4:6]
        return f"&H00{bb}{gg}{rr}"
    if len(value) == 8:
        aa, rr, gg, bb = value[0:2], value[2:4], value[4:6], value[6:8]
        return f"&H{aa}{bb}{gg}{rr}"
    raise ValueError(f"Unsupported color format: {hex_color}")


def _escape_ass(text: str) -> str:
    return text.replace("\\", r"\\").replace("{", r"\{").replace("}", r"\}")


def _animation_prefix(style: SubtitleStyle) -> str:
    if style.animation == "fade":
        return r"{\fad(80,120)}"
    if style.animation == "pop":
        return r"{\fscx80\fscy80\t(0,140,\fscx100\fscy100)}"
    if style.animation == "bounce":
        return r"{\fscx75\fscy75\t(0,120,\fscx108\fscy108)\t(120,220,\fscx100\fscy100)}"
    return ""


def _karaoke_text(segment: SubtitleSegment, style: SubtitleStyle) -> str:
    if style.animation != "word_by_word" and "highlight" not in style.name.lower():
        return _animation_prefix(style) + _escape_ass(segment.text)

    edited_tokens = [token for token in segment.text.split() if token]
    original_tokens = [word.text for word in segment.words if word.text]
    if edited_tokens and edited_tokens != original_tokens:
        duration_cs = max(1, round(segment.duration() * 100 / max(1, len(edited_tokens))))
        parts: list[str] = []
        prefix = _animation_prefix(style)
        if prefix:
            parts.append(prefix)
        for token in edited_tokens:
            parts.append(rf"{{\k{duration_cs}}}{_escape_ass(token)}")
        return " ".join(parts).strip()

    parts: list[str] = []
    prefix = _animation_prefix(style)
    if prefix:
        parts.append(prefix)
    for word in segment.words:
        duration_cs = max(1, round((word.end - word.start) * 100))
        parts.append(rf"{{\k{duration_cs}}}{_escape_ass(word.text)}")
    return " ".join(parts).strip()


def write_ass_subtitles(
    output_path: str | Path,
    segments: list[SubtitleSegment],
    style: SubtitleStyle,
    video_width: int,
    video_height: int,
) -> Path:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    margin_l = 20
    margin_r = 20
    margin_v = style.margin_v
    position_override = ""
    if style.custom_x is not None and style.custom_y is not None:
        position_override = rf"\pos({int(style.custom_x)},{int(style.custom_y)})"

    script = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {video_width}",
        f"PlayResY: {video_height}",
        "",
        "[V4+ Styles]",
        "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding",
        (
            "Style: Default,"
            f"{style.font_family},{style.font_size},{_ass_color(style.primary_color)},{_ass_color(style.secondary_color)},"
            f"{_ass_color(style.outline_color)},{_ass_color(style.background_color)},{-1 if style.bold else 0},"
            f"{-1 if style.italic else 0},0,0,100,100,0,0,1,{style.outline},{style.shadow},{style.alignment},"
            f"{margin_l},{margin_r},{margin_v},1"
        ),
        "",
        "[Events]",
        "Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text",
    ]

    for segment in segments:
        text = _karaoke_text(segment, style)
        if position_override:
            text = "{" + position_override + "}" + text
        script.append(
            f"Dialogue: 0,{_ass_timestamp(segment.start)},{_ass_timestamp(segment.end)},Default,,0,0,0,,{text}"
        )

    output_path.write_text("\n".join(script), encoding="utf-8")
    return output_path
