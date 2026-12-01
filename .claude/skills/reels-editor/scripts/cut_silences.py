#!/usr/bin/env python3
"""Remove silent stretches from a video using ffmpeg silencedetect."""

import argparse
import re
import subprocess
import sys


def detect_silences(path: str, threshold: float, min_silence: float) -> list[tuple[float, float]]:
    cmd = [
        "ffmpeg", "-hide_banner", "-nostats", "-i", path,
        "-af", f"silencedetect=noise={threshold}dB:d={min_silence}",
        "-f", "null", "-",
    ]
    out = subprocess.run(cmd, capture_output=True, text=True).stderr
    starts = [float(m) for m in re.findall(r"silence_start: (-?[\d.]+)", out)]
    ends = [float(m) for m in re.findall(r"silence_end: ([\d.]+)", out)]
    return list(zip(starts, ends + [float("inf")] * (len(starts) - len(ends))))


def duration(path: str) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
        capture_output=True, text=True, check=True,
    ).stdout
    return float(out.strip())


def keep_segments(silences, total: float, padding: float) -> list[tuple[float, float]]:
    keep, cursor = [], 0.0
    for start, end in silences:
        seg_end = min(total, max(0.0, start) + padding)
        if seg_end - cursor > 0.05:
            keep.append((cursor, seg_end))
        cursor = max(cursor, min(total, end) - padding)
    if total - cursor > 0.05:
        keep.append((cursor, total))
    return keep


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input")
    p.add_argument("output")
    p.add_argument("--threshold", type=float, default=-35.0, help="silence level in dB")
    p.add_argument("--min-silence", type=float, default=0.45, help="seconds")
    p.add_argument("--padding", type=float, default=0.08, help="seconds kept around speech")
    a = p.parse_args()

    total = duration(a.input)
    segments = keep_segments(detect_silences(a.input, a.threshold, a.min_silence), total, a.padding)
    if not segments:
        print("No speech found; try a lower --threshold", file=sys.stderr)
        return 1

    expr = "+".join(f"between(t,{s:.3f},{e:.3f})" for s, e in segments)
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", a.input,
        "-vf", f"select='{expr}',setpts=N/FRAME_RATE/TB",
        "-af", f"aselect='{expr}',asetpts=N/SR/TB",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-c:a", "aac", "-b:a", "192k",
        a.output,
    ]
    subprocess.run(cmd, check=True)
    kept = sum(e - s for s, e in segments)
    print(f"{len(segments)} segments kept: {kept:.1f}s of {total:.1f}s ({total - kept:.1f}s removed)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
