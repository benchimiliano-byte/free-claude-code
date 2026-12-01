#!/usr/bin/env python3
"""Transcribe a video with faster-whisper and write word-highlighted ASS captions for 1080x1920."""

import argparse
import sys

# Font, size (px), primary/highlight colors (&HBBGGRR&), outline, vertical margin from bottom.
STYLE = {
    "font": "DejaVu Sans",
    "size": 86,
    "primary": "&H00FFFFFF",
    "highlight": "&H0000E5FF",
    "outline": 6,
    "margin_v": 520,
}


def ts(sec: float) -> str:
    cs = int(round(sec * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def header() -> str:
    s = STYLE
    return (
        "[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\nWrapStyle: 2\n\n"
        "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, "
        "Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Cap,{s['font']},{s['size']},{s['primary']},{s['primary']},&H00000000,&H80000000,"
        f"-1,0,0,0,100,100,0,0,1,{s['outline']},2,2,60,60,{s['margin_v']},1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input")
    p.add_argument("output")
    p.add_argument("--model", default="small")
    p.add_argument("--language", default=None)
    p.add_argument("--words-per-line", type=int, default=3)
    p.add_argument("--uppercase", action="store_true")
    a = p.parse_args()

    try:
        from faster_whisper import WhisperModel
    except ImportError:
        print("Install faster-whisper first: pip install faster-whisper", file=sys.stderr)
        return 1

    model = WhisperModel(a.model, device="auto", compute_type="int8")
    segments, _ = model.transcribe(a.input, language=a.language, word_timestamps=True, vad_filter=True)
    words = [w for seg in segments for w in (seg.words or [])]

    lines = [header()]
    for i in range(0, len(words), a.words_per_line):
        group = words[i : i + a.words_per_line]
        texts = [w.word.strip() for w in group]
        if a.uppercase:
            texts = [t.upper() for t in texts]
        for j, w in enumerate(group):
            end = group[j + 1].start if j + 1 < len(group) else w.end
            parts = [
                f"{{\\c{STYLE['highlight']}}}{t}{{\\c{STYLE['primary']}}}" if k == j else t
                for k, t in enumerate(texts)
            ]
            lines.append(f"Dialogue: 0,{ts(w.start)},{ts(end)},Cap,,0,0,0,,{' '.join(parts)}\n")

    with open(a.output, "w", encoding="utf-8") as f:
        f.writelines(lines)
    print(f"{len(words)} words -> {a.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
