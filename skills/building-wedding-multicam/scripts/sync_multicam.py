#!/usr/bin/env python3
"""Auto-sync raw Ceremony or Speeches camera + audio files into a CapCut-ready nest.json.

Usage:
  python3 sync_multicam.py <media_folder> <out_nest.json> [--ref <reference_file>] [--max-lag 180] [--name Ceremony]

Why this exists for CapCut:
Premiere editors pre-sync a multicam nest inside Premiere; CapCut Desktop v6+/v9+ encrypts
saved drafts and has no native FCP7 <multiclip> nest. This script finds all video angles
(.mp4/.mov) and external mic recordings (.wav/.mp3/.m4a) in <media_folder>, computes
audio cross-correlation offsets against the reference track (pure Python + ffmpeg), and
writes a normalized `nest.json` directly usable by prep_sources.py, motion_scan.py,
plan_sheet.py, and build_multicam_capcut.py.
"""
import argparse
import array
import json
import math
import os
import subprocess
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CULL_SCRIPTS = os.path.abspath(os.path.join(SCRIPT_DIR, "..", "..", "culling-wedding-footage", "scripts"))
if CULL_SCRIPTS not in sys.path:
    sys.path.insert(0, CULL_SCRIPTS)

from capcut_draft import probe_media

VIDEO_EXTS = (".mp4", ".mov", ".m4v", ".mkv")
AUDIO_EXTS = (".wav", ".mp3", ".m4a", ".aac", ".flac")


def envelope(path: str, hop: int) -> list[float]:
    raw = subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-i", path, "-map", "0:a:0", "-ac", "1", "-ar", "4000", "-f", "f32le", "-"],
        capture_output=True,
        check=True,
    ).stdout
    a = array.array("f")
    a.frombytes(raw)
    out = [math.sqrt(sum(v * v for v in a[i : i + hop]) / hop) for i in range(0, len(a) - hop, hop)]
    if not out:
        return [0.0]
    m = sum(out) / len(out)
    sd = math.sqrt(sum((x - m) ** 2 for x in out) / len(out)) or 1.0
    return [(x - m) / sd for x in out]


def best_lag(a: list[float], b: list[float], lags: range) -> tuple[float, int]:
    def score(L: int) -> float:
        lo, hi = max(0, -L), min(len(b), len(a) - L)
        if hi <= lo:
            return -1e9
        return sum(a[t + L] * b[t] for t in range(lo, hi)) / (hi - lo)

    return max((score(L), L) for L in lags)


def find_offset(ref_env_coarse, ref_env_fine, other_path: str, max_lag: float) -> tuple[float, float]:
    """Return (seconds other starts after ref, coarse correlation)."""
    o_coarse = envelope(other_path, 80)
    corr, L = best_lag(ref_env_coarse, o_coarse, range(-int(max_lag * 50), int(max_lag * 50) + 1))
    o_fine = envelope(other_path, 8)
    _, L2 = best_lag(ref_env_fine, o_fine, range(L * 10 - 30, L * 10 + 31))
    return round(L2 / 500.0, 3), round(corr, 3)


def main() -> None:
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    ap = argparse.ArgumentParser(description="Auto-sync camera angles and lav mics into nest.json for CapCut.")
    ap.add_argument("media_folder", help="Folder containing synced ceremony/speeches camera videos and audio WAVs")
    ap.add_argument("out_nest", help="Output nest.json path")
    ap.add_argument("--ref", default=None, help="Reference media file (default: longest audio or video file)")
    ap.add_argument("--max-lag", type=float, default=180.0, help="Max start-time difference in seconds (default: 180)")
    ap.add_argument("--name", default=None, help="Nest name (default: folder basename)")
    args = ap.parse_args()

    videos, audios = [], []
    for root, _, files in os.walk(args.media_folder):
        for fn in sorted(files):
            if fn.startswith("."):
                continue
            p = os.path.abspath(os.path.join(root, fn))
            low = fn.lower()
            if low.endswith(VIDEO_EXTS):
                videos.append(p)
            elif low.endswith(AUDIO_EXTS):
                audios.append(p)

    if not videos:
        sys.exit(f"No video files found in {args.media_folder}")

    probed = {p: probe_media(p) for p in videos + audios}
    ref_path = os.path.abspath(args.ref) if args.ref else max(
        (audios or videos), key=lambda p: probed[p]["dur"]
    )
    print(f"Reference track: {os.path.basename(ref_path)} ({probed[ref_path]['dur']:.1f} s)")
    ref_coarse = envelope(ref_path, 80)
    ref_fine = envelope(ref_path, 8)

    # raw_start[p] = seconds p starts relative to ref_path (can be negative if p started earlier)
    raw_start = {ref_path: 0.0}
    for p in videos + audios:
        if p == ref_path:
            continue
        if not probed[p]["has_audio"]:
            print(f"  WARN {os.path.basename(p)}: no audio stream, setting offset=0.0")
            raw_start[p] = 0.0
            continue
        off, corr = find_offset(ref_coarse, ref_fine, p, args.max_lag)
        raw_start[p] = off
        print(f"  {os.path.basename(p):36s} starts {off:+8.3f} s vs ref (corr={corr:.2f})")

    # Shift timeline so the earliest file starts at nest time t=0
    t0 = min(raw_start.values())
    tracks = []
    for idx, vp in enumerate(sorted(videos)):
        st = round(raw_start[vp] - t0, 3)
        dur = probed[vp]["dur"]
        tracks.append(
            {
                "type": "video",
                "index": idx,
                "items": [
                    {
                        "start": st,
                        "end": round(st + dur, 3),
                        "in": 0.0,
                        "name": os.path.basename(vp),
                        "path": vp,
                    }
                ],
            }
        )
    for idx, apath in enumerate(sorted(audios)):
        st = round(raw_start[apath] - t0, 3)
        dur = probed[apath]["dur"]
        tracks.append(
            {
                "type": "audio",
                "index": idx,
                "items": [
                    {
                        "start": st,
                        "end": round(st + dur, 3),
                        "in": 0.0,
                        "name": os.path.basename(apath),
                        "path": apath,
                    }
                ],
            }
        )

    nest = {
        "name": args.name or os.path.basename(os.path.abspath(args.media_folder)),
        "fps": probed[videos[0]]["fps"] or 25.0,
        "tracks": tracks,
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.out_nest)), exist_ok=True)
    with open(args.out_nest, "w", encoding="utf-8") as f:
        json.dump(nest, f, ensure_ascii=False, indent=1)
    print(f"Wrote {args.out_nest}: {len(videos)} video angles, {len(audios)} audio mics")


if __name__ == "__main__":
    main()
