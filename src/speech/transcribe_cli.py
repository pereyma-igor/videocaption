from __future__ import annotations

import argparse
import sys
from pathlib import Path

from src.speech.transcription import (
    TranscriptionService,
    word_timings_to_json,
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--video", required=True)
    parser.add_argument("--language", default="uk")
    parser.add_argument("--model", default="small")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    service = TranscriptionService(model_size=args.model)
    words = service.transcribe_video(args.video, language=args.language)
    Path(args.output).write_text(word_timings_to_json(words), encoding="utf-8")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Transcription subprocess failed: {exc}", file=sys.stderr)
        raise
