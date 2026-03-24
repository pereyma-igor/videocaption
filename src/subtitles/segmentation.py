from __future__ import annotations

import re
import uuid

from src.models import SubtitleSegment, WordTiming

SENTENCE_END_RE = re.compile(r"[.!?…]$")


def build_segments(
    words: list[WordTiming],
    min_words: int = 3,
    max_words: int = 6,
    max_gap_seconds: float = 0.65,
) -> list[SubtitleSegment]:
    if not words:
        return []

    segments: list[SubtitleSegment] = []
    current: list[WordTiming] = []

    def flush() -> None:
        nonlocal current
        if not current:
            return
        text = " ".join(word.text for word in current).strip()
        segments.append(
            SubtitleSegment(
                id=str(uuid.uuid4()),
                text=text,
                start=current[0].start,
                end=current[-1].end,
                words=current.copy(),
            )
        )
        current = []

    for index, word in enumerate(words):
        current.append(word)
        next_word = words[index + 1] if index + 1 < len(words) else None
        size_limit = len(current) >= max_words
        sentence_break = SENTENCE_END_RE.search(word.text) and len(current) >= min_words
        long_pause = (
            next_word is None
            or next_word.start - word.end > max_gap_seconds
            or next_word.start - word.start > 3.8
        )
        if size_limit or sentence_break or (long_pause and len(current) >= min_words):
            flush()

    flush()
    return segments


def split_segment(segment: SubtitleSegment) -> list[SubtitleSegment]:
    if len(segment.words) < 2:
        midpoint = segment.start + segment.duration() / 2
        return [
            SubtitleSegment(id=str(uuid.uuid4()), text=segment.text, start=segment.start, end=midpoint, words=[]),
            SubtitleSegment(id=str(uuid.uuid4()), text=segment.text, start=midpoint, end=segment.end, words=[]),
        ]

    split_index = max(1, len(segment.words) // 2)
    left_words = segment.words[:split_index]
    right_words = segment.words[split_index:]
    return [
        SubtitleSegment(
            id=str(uuid.uuid4()),
            text=" ".join(word.text for word in left_words),
            start=left_words[0].start,
            end=left_words[-1].end,
            words=left_words,
        ),
        SubtitleSegment(
            id=str(uuid.uuid4()),
            text=" ".join(word.text for word in right_words),
            start=right_words[0].start,
            end=right_words[-1].end,
            words=right_words,
        ),
    ]


def merge_segments(left: SubtitleSegment, right: SubtitleSegment) -> SubtitleSegment:
    return SubtitleSegment(
        id=str(uuid.uuid4()),
        text=f"{left.text} {right.text}".strip(),
        start=min(left.start, right.start),
        end=max(left.end, right.end),
        words=[*left.words, *right.words],
    )
