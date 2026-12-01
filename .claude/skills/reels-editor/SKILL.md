---
name: reels-editor
description: Edit vertical short videos (Reels, TikTok, Shorts) from raw footage with ffmpeg — cut silences, reframe to 9:16, color grade, burned-in word-timed captions, b-roll overlays, background music with ducking, loudness to -14 LUFS, and a 1080x1920 render. Use when the user asks to edit, cut, caption, grade or render a video or reel.
---

# Reels editor

Pipeline for turning raw talking-head footage into a finished vertical reel.
Every step is a separate file in a working folder so any step can be redone.

## 0. Setup

- Work in a folder `edit/` next to the source. Never overwrite the user's original.
- Inspect first: `ffprobe -v error -show_entries stream=codec_type,width,height,r_frame_rate:format=duration -of json INPUT`
- Captions need a transcriber: `pip install faster-whisper` (CPU works; use model `small` or `medium`).

## 1. Cut silences and retakes (`razor`)

```bash
python3 .claude/skills/reels-editor/scripts/cut_silences.py INPUT edit/01_cut.mp4 \
  --threshold -35 --min-silence 0.45 --padding 0.08
```

Raise `--threshold` (e.g. -30) for noisy rooms. For retakes, transcribe first
(step 4), find repeated sentences, and drop the earlier take with
`select`/`aselect` or by trimming segments.

## 2. Reframe to 9:16

Centered crop from 16:9:
```bash
ffmpeg -i edit/01_cut.mp4 -vf "crop=ih*9/16:ih,scale=1080:1920:flags=lanczos,setsar=1" \
  -c:a copy edit/02_vertical.mp4
```
Off-center subject: replace the crop x with an offset, e.g. `crop=ih*9/16:ih:iw*0.6-ih*9/32:0`.
Already vertical: just `scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2`.

Punch-in zoom for emphasis between t=3 and t=5:
`zoompan` is slow; prefer `crop` with expressions:
`crop=w='if(between(t,3,5),iw/1.15,iw)':h='if(between(t,3,5),ih/1.15,ih)',scale=1080:1920`

## 3. Color grade (`grade`)

Quick look with `eq` + `curves`:
```bash
ffmpeg -i edit/02_vertical.mp4 -vf "eq=contrast=1.08:saturation=1.15:gamma=0.98,curves=preset=medium_contrast,unsharp=5:5:0.4" \
  -c:a copy edit/03_graded.mp4
```
With a LUT: `-vf "lut3d=file=look.cube"`.
Warm: `colorbalance=rs=0.05:gs=0.0:bs=-0.05`. Cool: invert the signs.

## 4. Captions (`caps`)

```bash
python3 .claude/skills/reels-editor/scripts/make_captions.py edit/03_graded.mp4 edit/captions.ass \
  --model small --language es --words-per-line 3
ffmpeg -i edit/03_graded.mp4 -vf "ass=edit/captions.ass" -c:a copy edit/04_captioned.mp4
```
The script writes an ASS file with big bold centered words and the active word
highlighted. Style is in the script's `STYLE` constant (font, size, colors, y-position).

## 5. B-roll overlays (`broll`)

Cover the speaker with a clip from t=4 to t=7:
```bash
ffmpeg -i edit/04_captioned.mp4 -i broll.mp4 -filter_complex \
 "[1:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setpts=PTS-STARTPTS+4/TB[b]; \
  [0:v][b]overlay=enable='between(t,4,7)':eof_action=pass[v]" \
 -map "[v]" -map 0:a -c:a copy edit/05_broll.mp4
```
Burn captions after b-roll if captions must stay on top (swap steps 4 and 5).
B-roll can come from AI video generators (Higgsfield, Kling, Veo, etc.) or stock.

## 6. Audio mix (`mix`)

Music under voice with sidechain ducking, then loudness to -14 LUFS (Instagram/TikTok):
```bash
ffmpeg -i edit/05_broll.mp4 -stream_loop -1 -i music.mp3 -filter_complex \
 "[1:a]volume=0.35[m];[m][0:a]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=300[duck]; \
  [0:a][duck]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[a]" \
 -map 0:v -map "[a]" -c:v copy -shortest edit/06_mixed.mp4
```
Voice only: `-af "highpass=f=80,afftdn=nf=-25,acompressor=threshold=-18dB:ratio=3,loudnorm=I=-14:TP=-1.5"`.

## 7. Final render

```bash
ffmpeg -i edit/06_mixed.mp4 -c:v libx264 -preset slow -crf 18 -pix_fmt yuv420p \
  -r 30 -c:a aac -b:a 192k -movflags +faststart edit/final_1080x1920.mp4
```

## 8. QA

- `ffprobe` the output: 1080x1920, h264, yuv420p, aac.
- Loudness check: `ffmpeg -i edit/final_1080x1920.mp4 -af ebur128 -f null - 2>&1 | tail -12` → I ≈ -14 LUFS.
- Extract frames to look at captions/grade: `ffmpeg -i edit/final_1080x1920.mp4 -vf fps=1/3 edit/qa_%02d.png`, then view them.
- Report each step's output and anything that needs the user's judgment (retakes removed, b-roll timing).

## Parallel "swarm" editing

For long projects, run independent steps as parallel subagents on separate
segments (split with `-ss/-to`, edit, then join with the concat demuxer).
Grade and captions depend on the cut, so cut first; b-roll and music can be
prepared in parallel with captions.
