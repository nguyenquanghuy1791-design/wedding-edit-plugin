#!/usr/bin/env python3
"""Build one native CapCut Desktop draft project per wedding stringout from a cull plan.

Usage:
  python3 build_stringout_capcut.py <plan.json> [drafts_dir]
      [--suffix " - AI"] [--gap 2] [--fps 25] [--aspect 16:9|9:16]
      [--register] [--no-markers] [--also-xml xml_dir]

plan.json:
  {"sequences": [{"name": "Morning", "sections": [{"name": "Bride Prep", "colour": "Rose",
   "clips": [{"path": ..., "in": s, "out": s, "track": 1, "at": 0}, ...]}, ...]}, ...]}

What it creates in CapCut:
- One non-destructive CapCut draft folder per sequence (e.g. "Morning - AI", "Reception - AI", "Evening - AI").
- V1: selects back to back in plan order, separated by --gap seconds between moments.
- V2+: stacked multi-angle clips (e.g. First Dance), aligned at "at" seconds after the V1 clip start.
- Top Text Track: colour-coded section markers ([Bride Prep], [Portraits], [Dancing], ...)
  since CapCut Desktop does not have Premiere's per-clip colour labels.
- Optional --register: safely registers the new drafts in CapCut's root_meta_info.json
  (backs up root_meta_info.json.bak first) so they appear immediately in CapCut's Projects list.
"""
import argparse
import json
import os
import subprocess
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from capcut_draft import COLOUR_HEX, CapCutDraft, find_capcut_drafts_dir, probe_media


def resolve_canvas(aspect: str, first_clip_path: str | None) -> tuple[int, int, str]:
    if aspect == "9:16":
        return 1080, 1920, "9:16"
    if aspect == "16:9":
        return 1920, 1080, "16:9"
    if first_clip_path:
        info = probe_media(first_clip_path)
        return info["width"], info["height"], "original"
    return 1920, 1080, "16:9"


def build_sequence(sq: dict, drafts_root: str, args: argparse.Namespace) -> str:
    name = sq["name"] + args.suffix
    first_path = None
    for sec in sq.get("sections", []):
        if sec.get("clips"):
            first_path = sec["clips"][0]["path"]
            break

    w, h, ratio = resolve_canvas(args.aspect, first_path)
    fps = args.fps
    if fps <= 0 and first_path:
        fps = probe_media(first_path)["fps"] or 25.0

    draft = CapCutDraft(name=name, width=w, height=h, fps=fps, ratio=ratio)
    cursor = 0.0
    v1_start = 0.0
    total_clips = 0

    for k, sec in enumerate(sq.get("sections", [])):
        col = sec.get("colour", "Yellow")
        if col not in COLOUR_HEX:
            raise ValueError(f"{sec['name']}: unknown colour {col!r}")
        if k > 0 and sec.get("clips"):
            cursor += args.gap

        sec_start = cursor
        for c in sec.get("clips", []):
            tn = int(c.get("track", 1))
            src_in = float(c["in"])
            dur = float(c["out"]) - src_in
            if dur <= 0:
                continue
            st = cursor if tn == 1 else v1_start + float(c.get("at", 0.0))
            if tn == 1:
                v1_start = st
            draft.add_video_segment(
                track_idx=tn - 1,
                path=c["path"],
                target_start_s=st,
                src_in_s=src_in,
                dur_s=dur,
                volume_db=0.0,
                mute=(tn > 1),  # avoid phase echo on stacked second angles; keep V1 audio active
            )
            cursor = max(cursor, st + dur)
            total_clips += 1

        if not args.no_markers and cursor > sec_start:
            banner_dur = min(3.0, cursor - sec_start)
            draft.add_section_marker(sec_start, banner_dur, sec["name"], col)

    out_dir = draft.save(drafts_root, register=args.register)
    print(f"{out_dir}: {len(sq.get('sections', []))} sections, {total_clips} clips, {cursor:.1f} s ({w}x{h} @ {fps:g}fps)")
    return out_dir


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    ap = argparse.ArgumentParser(description="Build CapCut Desktop stringout drafts from a cull plan.")
    ap.add_argument("plan", help="Path to cull plan.json")
    ap.add_argument("drafts_dir", nargs="?", default=None, help="Output CapCut drafts root (default: auto-detected)")
    ap.add_argument("--suffix", default=" - AI", help='Draft name suffix (default: " - AI")')
    ap.add_argument("--gap", type=float, default=2.0, help="Seconds of gap between moment sections (default: 2)")
    ap.add_argument("--fps", type=float, default=25.0, help="Timeline FPS; 0 = auto from first clip (default: 25)")
    ap.add_argument("--aspect", choices=["auto", "16:9", "9:16"], default="auto", help="Canvas aspect ratio")
    ap.add_argument("--register", action="store_true", help="Register created drafts in CapCut root_meta_info.json")
    ap.add_argument("--no-markers", action="store_true", help="Disable colour-coded section banner text track")
    ap.add_argument("--also-xml", default=None, help="Optionally also export FCP7 XML into this folder")
    args = ap.parse_args()

    drafts_root = os.path.expanduser(args.drafts_dir) if args.drafts_dir else find_capcut_drafts_dir()
    plan = json.load(open(args.plan, encoding="utf-8"))
    for sq in plan.get("sequences", []):
        build_sequence(sq, drafts_root, args)

    if args.also_xml:
        xml_script = os.path.join(SCRIPT_DIR, "build_stringout.py")
        if os.path.exists(xml_script):
            subprocess.run(
                [sys.executable, "-I", xml_script, args.plan, args.also_xml, "--suffix", args.suffix, "--gap", str(args.gap), "--fps", str(int(args.fps or 25))],
                check=True,
            )


if __name__ == "__main__":
    main()
