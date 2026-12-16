#!/usr/bin/env python3
"""Build a CapCut Desktop Ceremony / Speeches multicam draft from a cut plan and nest.json.

Usage:
  python3 build_multicam_capcut.py <plan.json> <nest.json> [drafts_dir]
      [--name "Ceremony - AI"] [--fps 25] [--aspect 16:9|9:16]
      [--mode flat|stacked] [--register] [--no-markers]
  python3 build_multicam_capcut.py check <plan.json> <draft_dir_or_dump.json>

Modes tailored for CapCut Desktop:
- flat (clean switched timeline): V1 holds the active switched camera cuts in sequence (camera
  audio muted); each external lav/recorder mic sits on its own Audio track with gain_db levels
  and optional fade_out_s; ceremony tail clips carry camera sound.
- stacked (CapCut re-switchable multicam): V1 holds the switched active cuts AND V2..Vn hold the
  full synced reference angles with `visible: false` (disabled) so you can re-switch any moment
  inside CapCut by splitting and toggling visibility (V key) without losing sync.
"""
import argparse
import json
import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CULL_SCRIPTS = os.path.abspath(os.path.join(SCRIPT_DIR, "..", "..", "culling-wedding-footage", "scripts"))
if CULL_SCRIPTS not in sys.path:
    sys.path.insert(0, CULL_SCRIPTS)

from capcut_draft import CapCutDraft, dump_capcut_draft, find_capcut_drafts_dir, probe_media


def check_build(plan_path: str, target_path: str) -> bool:
    plan = json.load(open(plan_path, encoding="utf-8"))
    if os.path.isdir(target_path) or target_path.endswith(("draft_content.json", "draft_info.json")):
        dump = dump_capcut_draft(target_path)
    else:
        dump = json.load(open(target_path, encoding="utf-8"))

    s0 = plan["video"][0]["start"]
    v1 = next((t["items"] for t in dump["tracks"] if t["type"] == "video" and t["index"] == 0), [])
    mc_cuts = v1[: len(plan["video"])]
    bad = []
    for p, d in zip(plan["video"], mc_cuts):
        expected_start = round(p["start"] - s0, 3)
        expected_dur = round(p["end"] - p["start"], 3)
        got_dur = round(d["end"] - d["start"], 3)
        if abs(expected_start - d["start"]) > 0.08 or abs(expected_dur - got_dur) > 0.08:
            bad.append((expected_start, d["start"], expected_dur, got_dur))
    aud = sum(len(t["items"]) for t in dump["tracks"] if t["type"] == "audio")
    print(f"picture cuts: plan {len(plan['video'])}, built {len(mc_cuts)}, mismatched {len(bad)} {bad[:5]}")
    print(f"audio clips built: {aud}")
    return not bad and len(mc_cuts) == len(plan["video"])


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    if sys.argv[1] == "check":
        if len(sys.argv) < 4:
            sys.exit("Usage: python3 build_multicam_capcut.py check <plan.json> <draft_dir_or_dump.json>")
        sys.exit(0 if check_build(sys.argv[2], sys.argv[3]) else 1)

    ap = argparse.ArgumentParser(description="Build CapCut multicam draft from plan.json and nest.json.")
    ap.add_argument("plan")
    ap.add_argument("nest")
    ap.add_argument("drafts_dir", nargs="?", default=None)
    ap.add_argument("--name", default="Ceremony - AI")
    ap.add_argument("--fps", type=float, default=25.0)
    ap.add_argument("--aspect", choices=["auto", "16:9", "9:16"], default="auto")
    ap.add_argument("--mode", choices=["flat", "stacked"], default="stacked")
    ap.add_argument("--register", action="store_true")
    ap.add_argument("--no-markers", action="store_true")
    args = ap.parse_args()

    plan = json.load(open(args.plan, encoding="utf-8"))
    nest = json.load(open(args.nest, encoding="utf-8"))
    drafts_root = os.path.expanduser(args.drafts_dir) if args.drafts_dir else find_capcut_drafts_dir()

    # Extract video angles from nest: source_time = nest_time + off
    angles = []
    for t in sorted((t for t in nest["tracks"] if t["type"] == "video"), key=lambda t: t["index"]):
        if not t.get("items"):
            continue
        item = t["items"][0]
        off = round(float(item.get("in", 0.0)) - float(item.get("start", 0.0)), 3)
        angles.append({"path": item["path"], "off": off, "name": item.get("name") or os.path.basename(item["path"])})
    if not angles:
        sys.exit("nest.json has no video angle tracks")

    p0 = probe_media(angles[0]["path"])
    if args.aspect == "9:16":
        w, h, ratio = 1080, 1920, "9:16"
    elif args.aspect == "16:9":
        w, h, ratio = 1920, 1080, "16:9"
    else:
        w, h, ratio = p0["width"], p0["height"], "original"
    fps = args.fps or p0["fps"] or 25.0

    draft = CapCutDraft(name=args.name, width=w, height=h, fps=fps, ratio=ratio)
    s0 = float(plan["video"][0]["start"])
    mc_end = 0.0

    # 1. Switched main video cuts on V1 (muted camera audio so external mics drive sound)
    for cut in plan["video"]:
        ang = angles[int(cut["angle"])]
        t_start = float(cut["start"]) - s0
        dur = float(cut["end"]) - float(cut["start"])
        src_in = max(0.0, float(cut["start"]) + ang["off"])
        draft.add_video_segment(
            track_idx=0,
            path=ang["path"],
            target_start_s=t_start,
            src_in_s=src_in,
            dur_s=dur,
            mute=True,
            extra_note=f"Angle {int(cut['angle']) + 1}: {ang['name']}",
        )
        mc_end = max(mc_end, t_start + dur)

    # Optional stacked reference angles on V2..Vn (hidden/disabled for easy re-switching in CapCut)
    if args.mode == "stacked":
        for idx, ang in enumerate(angles):
            src_in = max(0.0, s0 + ang["off"])
            t_offset = max(0.0, -(s0 + ang["off"]))
            dur = max(0.0, mc_end - t_offset)
            if dur > 0.1:
                draft.add_video_segment(
                    track_idx=idx + 1,
                    path=ang["path"],
                    target_start_s=t_offset,
                    src_in_s=src_in,
                    dur_s=dur,
                    visible=False,
                    mute=True,
                    extra_note=f"Ref Angle {idx + 1}: {ang['name']}",
                )

    # 2. Tail clips (signing, confetti exit) with camera audio enabled
    tail_end = mc_end
    for tail in plan.get("tail", []):
        tn = max(1, int(tail.get("track", 1)))
        st = mc_end + float(tail.get("start", 0.0))
        dur = float(tail["dur"])
        src_in = float(tail.get("src_in", 0.0))
        use_audio = bool(tail.get("audio", True))
        gain_db = float(tail.get("gain_db", 0.0))
        draft.add_video_segment(
            track_idx=tn - 1,
            path=tail["file"],
            target_start_s=st,
            src_in_s=src_in,
            dur_s=dur,
            volume_db=gain_db,
            mute=not use_audio,
        )
        tail_end = max(tail_end, st + dur)

    # 3. Audio tracks: one track per microphone source (nest lavs + extra_sources)
    mics: dict[str, tuple[str, float]] = {}
    for t in nest["tracks"]:
        if t["type"] == "audio" and t.get("items"):
            item = t["items"][0]
            stem = os.path.splitext(os.path.basename(item["path"]))[0].replace(" ", "_")
            mics[stem] = (item["path"], float(item.get("in", 0.0)) - float(item.get("start", 0.0)))
    for name, ex in plan.get("extra_sources", {}).items():
        mics[name] = (ex["path"], float(ex["offset"]))

    mic_track_idx: dict[str, int] = {}
    fade_out_s = float(plan.get("fade_out_s", 0.0))
    for seg in plan.get("audio", []):
        mname = seg["mic"]
        if mname not in mics:
            raise KeyError(f"Audio mic {mname!r} not found in nest.json or extra_sources ({sorted(mics)})")
        mpath, moff = mics[mname]
        if mname not in mic_track_idx:
            mic_track_idx[mname] = len(mic_track_idx)
        t_start = float(seg["start"]) - s0
        dur = float(seg["end"]) - float(seg["start"])
        src_in = max(0.0, float(seg["start"]) + moff)
        gain_db = float(seg.get("gain_db", 0.0))
        is_last = abs((t_start + dur) - mc_end) < 0.5
        draft.add_audio_segment(
            track_idx=mic_track_idx[mname],
            path=mpath,
            target_start_s=t_start,
            src_in_s=src_in,
            dur_s=dur,
            volume_db=gain_db,
            fade_out_s=fade_out_s if is_last else 0.0,
        )

    # Optional section markers if supplied in plan["sections"]
    if not args.no_markers:
        for sec in plan.get("sections", []):
            if isinstance(sec, dict):
                draft.add_section_marker(
                    max(0.0, float(sec["start"]) - s0),
                    min(3.0, float(sec.get("dur", 3.0))),
                    sec["name"],
                    sec.get("colour", "Cerulean"),
                )
            elif isinstance(sec, list) and len(sec) >= 2:
                draft.add_section_marker(max(0.0, float(sec[1]) - s0), 3.0, str(sec[0]), "Cerulean")

    out_dir = draft.save(drafts_root, register=args.register)
    print(
        f"{out_dir}: {len(plan['video'])} cuts ({args.mode}), {len(mic_track_idx)} mic tracks, "
        f"{len(plan.get('tail', []))} tail clips, {tail_end:.1f} s"
    )


if __name__ == "__main__":
    main()
