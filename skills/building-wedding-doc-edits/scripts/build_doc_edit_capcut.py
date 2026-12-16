#!/usr/bin/env python3
"""Assemble a full-day Wedding Documentary Edit as a native CapCut Desktop draft.

Usage:
  python3 build_doc_edit_capcut.py sections <sources_dir_or_plan> [<SourceName> ...]
      List each stringout's V1 sections (from CapCut draft folders, cull plan.json, or XML).
  python3 build_doc_edit_capcut.py build <doc_plan.json> [drafts_dir] [--register] [--no-markers]

CapCut-optimized features:
- Reads stringout sources directly from CapCut drafts (`<Source>/draft_content.json`),
  culling `plan.json`, OR legacy FCP7 XML (`<Source>.xml`) — zero Premiere export needed.
- Preserves all documentary ordering intelligence:
    * by_camera_time (merges multiple camera bodies by clock-corrected capture time)
    * interleave (parallel Bride/Groom prep storylines in blocks of >= min_run)
    * as_is (aerial/drone sequences)
    * stacked (First Dance: base wide angle on V1 with audio, beat-synced close cut-ins on V2)
    * range (slice of a finished Ceremony/Speeches CapCut draft, e.g. signing & confetti exit)
- Outputs a native CapCut Desktop draft with colour-coded section title banners on a top text
  track plus 2 empty Audio tracks reserved for Music 1 & Music 2.
"""
import argparse
import datetime as dt
import json
import os
import re
import sys
import urllib.parse
import xml.etree.ElementTree as ET
from typing import Any

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CULL_SCRIPTS = os.path.abspath(os.path.join(SCRIPT_DIR, "..", "..", "culling-wedding-footage", "scripts"))
if CULL_SCRIPTS not in sys.path:
    sys.path.insert(0, CULL_SCRIPTS)

from capcut_draft import CapCutDraft, dump_capcut_draft, find_capcut_drafts_dir, probe_media


def camera_prefix(name: str) -> str:
    return re.sub(r"\d+$", "", os.path.splitext(os.path.basename(name))[0])


class NormalizedSource:
    """Unified source reader supporting CapCut drafts, cull plan.json, and FCP7 XML."""

    def __init__(self, source_spec: str, name: str, gap_seconds: float = 1.0):
        self.name = name
        self.gap = gap_seconds
        self.vtracks: list[list[dict[str, Any]]] = []
        self.atracks: list[list[dict[str, Any]]] = []
        self.fps = 25.0
        self._load(source_spec)

    def _load(self, spec: str) -> None:
        # 1. Direct cull plan.json file (containing {"sequences": [...]})
        if os.path.isfile(spec) and spec.endswith(".json"):
            data = json.load(open(spec, encoding="utf-8"))
            if "sequences" in data:
                sq = next((s for s in data["sequences"] if s["name"] == self.name), None)
                if sq is None:
                    raise KeyError(f"Sequence {self.name!r} not in {spec}")
                self._load_from_plan_seq(sq)
                return
            if "tracks" in data:
                self._load_from_dump(data)
                return

        # 2. Directory containing CapCut draft folder(s) or XMLs
        cand_drafts = [
            os.path.join(spec, self.name),
            os.path.join(spec, f"{self.name} - AI"),
            os.path.join(spec, f"{self.name} - Claude"),
            spec,
        ]
        for d in cand_drafts:
            if os.path.isdir(d) and (
                os.path.exists(os.path.join(d, "draft_content.json"))
                or os.path.exists(os.path.join(d, "draft_info.json"))
            ):
                self._load_from_dump(dump_capcut_draft(d))
                return

        xml_path = os.path.join(spec, self.name + ".xml")
        if os.path.exists(xml_path):
            self._load_from_xml(xml_path)
            return

        raise FileNotFoundError(
            f"Could not find CapCut draft, plan sequence, or XML for {self.name!r} under {spec}"
        )

    def _load_from_plan_seq(self, sq: dict[str, Any]) -> None:
        vtracks: dict[int, list[dict[str, Any]]] = {}
        cursor = 0.0
        v1_start = 0.0
        for k, sec in enumerate(sq.get("sections", [])):
            if k > 0 and sec.get("clips"):
                cursor += max(self.gap + 0.5, 2.0)
            for c in sec.get("clips", []):
                tn = int(c.get("track", 1))
                src_in = float(c["in"])
                dur = float(c["out"]) - src_in
                st = cursor if tn == 1 else v1_start + float(c.get("at", 0.0))
                if tn == 1:
                    v1_start = st
                vtracks.setdefault(tn - 1, []).append(
                    {
                        "start": st,
                        "end": st + dur,
                        "in": src_in,
                        "out": src_in + dur,
                        "path": c["path"],
                        "name": os.path.basename(c["path"]),
                        "section_name": sec["name"],
                        "colour": sec.get("colour", "Yellow"),
                    }
                )
                cursor = max(cursor, st + dur)
        mx = max(vtracks.keys(), default=-1)
        self.vtracks = [vtracks.get(i, []) for i in range(mx + 1)]

    def _load_from_dump(self, dump: dict[str, Any]) -> None:
        self.fps = float(dump.get("fps", 25.0))
        vmap: dict[int, list[dict[str, Any]]] = {}
        amap: dict[int, list[dict[str, Any]]] = {}
        for t in dump.get("tracks", []):
            items = []
            for it in t.get("items", []):
                if not it.get("path"):
                    continue
                st, en = float(it["start"]), float(it["end"])
                src_in = float(it.get("in", 0.0))
                items.append(
                    {
                        "start": st,
                        "end": en,
                        "in": src_in,
                        "out": src_in + (en - st),
                        "path": it["path"],
                        "name": it.get("name") or os.path.basename(it["path"]),
                        "volume_db": float(it.get("volume_db", 0.0)),
                        "visible": it.get("visible", True),
                    }
                )
            if t["type"] == "video":
                vmap[int(t["index"])] = items
            elif t["type"] == "audio":
                amap[int(t["index"])] = items
        self.vtracks = [vmap.get(i, []) for i in range(max(vmap.keys(), default=-1) + 1)]
        self.atracks = [amap.get(i, []) for i in range(max(amap.keys(), default=-1) + 1)]

    def _load_from_xml(self, xml_path: str) -> None:
        seq = ET.parse(xml_path).getroot().find(".//sequence")
        self.fps = float(seq.findtext("rate/timebase") or 25)
        paths = {
            f.get("id"): urllib.parse.unquote(f.findtext("pathurl").replace("file://localhost", ""))
            for f in seq.iter("file")
            if f.findtext("pathurl")
        }
        for tr in seq.find("media/video").findall("track"):
            items = []
            for c in tr.findall("clipitem"):
                fid = c.find("file").get("id") if c.find("file") is not None else None
                st, en = int(c.findtext("start")), int(c.findtext("end"))
                inn, out = int(c.findtext("in")), int(c.findtext("out"))
                if fid in paths and st >= 0 and en > st:
                    items.append(
                        {
                            "start": st / self.fps,
                            "end": en / self.fps,
                            "in": inn / self.fps,
                            "out": out / self.fps,
                            "path": paths[fid],
                            "name": c.findtext("name") or os.path.basename(paths[fid]),
                        }
                    )
            self.vtracks.append(items)

    def sections(self) -> list[list[dict[str, Any]]]:
        if not self.vtracks or not self.vtracks[0]:
            return []
        clips = self.vtracks[0]
        out = [[clips[0]]]
        for c in clips[1:]:
            if c["start"] - out[-1][-1]["end"] > self.gap:
                out.append([c])
            else:
                out[-1].append(c)
        return out


def cmd_sections(source_root: str, names: list[str]) -> None:
    if os.path.isfile(source_root) and source_root.endswith(".json") and not names:
        data = json.load(open(source_root, encoding="utf-8"))
        names = [s["name"] for s in data.get("sequences", [])]
    for n in names:
        src = NormalizedSource(source_root, n, gap_seconds=1.0)
        for i, sec in enumerate(src.sections()):
            cams = sorted({camera_prefix(c["name"]) for c in sec})
            label = sec[0].get("section_name", "")
            tag = f" ({label})" if label else ""
            print(f"{n}[{i}]{tag} {sec[0]['start']:.2f}-{sec[-1]['end']:.2f}s clips={len(sec)} cameras={cams} first={sec[0]['name']}")
        for ti, clips in enumerate(src.vtracks[1:], 2):
            for c in clips:
                print(f"  V{ti} {c['start']:.2f}-{c['end']:.2f}s {c['name']}")


def cmd_build(plan_path: str, drafts_dir_override: str | None, register: bool, no_markers: bool) -> None:
    P = json.load(open(plan_path, encoding="utf-8"))
    source_root = P.get("sources_dir") or P.get("drafts_dir") or P.get("xml_dir") or P.get("cull_plan")
    fps = float(P.get("fps", 25.0))
    gap = float(P.get("section_gap_seconds", 1.0))
    offsets = P.get("clock_offsets", {})
    times = {r["name"]: r for r in json.load(open(P["capture_times"], encoding="utf-8"))} if P.get("capture_times") else {}

    srcs: dict[str, NormalizedSource] = {}

    def get_src(name: str) -> NormalizedSource:
        if name not in srcs:
            srcs[name] = NormalizedSource(source_root, name, gap_seconds=gap)
        return srcs[name]

    untimed: set[str] = set()

    def sort_key(c: dict[str, Any]) -> float:
        r = times.get(c["name"])
        if not r or not r.get("created"):
            untimed.add(c["name"])
            return float("inf")
        ts = dt.datetime.fromisoformat(r["created"].replace("Z", "+00:00")).timestamp()
        return ts - float(offsets.get(camera_prefix(c["name"]), 0.0)) + float(c["in"])

    def by_camera_time(clips: list[dict[str, Any]]) -> list[dict[str, Any]]:
        queues: dict[str, list[dict[str, Any]]] = {}
        for c in clips:
            queues.setdefault(camera_prefix(c["name"]), []).append(c)
        out = []
        while any(queues.values()):
            best_q = min((q for q in queues.values() if q), key=lambda q: sort_key(q[0]))
            out.append(best_q.pop(0))
        return out

    def interleave_blocks(a: list[dict[str, Any]], b: list[dict[str, Any]], min_run: int) -> list[dict[str, Any]]:
        a, b = by_camera_time(a), by_camera_time(b)
        out, cur, run = [], None, 0
        while a or b:
            if not a:
                pick = b
            elif not b:
                pick = a
            elif cur is not None and cur and run < min_run:
                pick = cur
            else:
                pick = a if sort_key(a[0]) <= sort_key(b[0]) else b
            if pick is not cur:
                cur, run = pick, 0
            out.append(pick.pop(0))
            run += 1
        return out

    # Determine canvas from first available clip
    aspect = P.get("aspect", "auto")
    w, h, ratio = (1080, 1920, "9:16") if aspect == "9:16" else (1920, 1080, "16:9")
    if aspect == "auto" and P.get("order"):
        s0 = get_src(P["order"][0]["source"])
        if s0.vtracks and s0.vtracks[0]:
            info = probe_media(s0.vtracks[0][0]["path"])
            w, h, ratio = info["width"], info["height"], "original"

    draft = CapCutDraft(name=P.get("name", "Wedding Doc Edit - AI"), width=w, height=h, fps=fps, ratio=ratio)
    cursor = 0.0
    section_marks = []
    palette = ["Violet", "Cerulean", "Rose", "Tan", "Green", "Yellow", "Mango", "Teal", "Purple", "Blue"]

    for step_idx, step in enumerate(P["order"]):
        s = get_src(step["source"])
        sec_start = cursor
        label = step["label"]
        colour = step.get("colour") or palette[step_idx % len(palette)]
        section_marks.append({"name": label, "start_seconds": round(sec_start, 3), "colour": colour})

        if "range" in step:
            lo, hi = float(step["range"][0]), float(step["range"][1])
            tracks = step.get("video_tracks", [1])
            for out_t, t_num in enumerate(tracks):
                if t_num - 1 >= len(s.vtracks):
                    continue
                for c in s.vtracks[t_num - 1]:
                    if c["end"] <= lo or c["start"] >= hi:
                        continue
                    clip_lo = max(c["start"], lo)
                    clip_hi = min(c["end"], hi)
                    dur = clip_hi - clip_lo
                    if dur <= 0.02:
                        continue
                    src_in = c["in"] + (clip_lo - c["start"])
                    draft.add_video_segment(
                        track_idx=out_t,
                        path=c["path"],
                        target_start_s=cursor + (clip_lo - lo),
                        src_in_s=src_in,
                        dur_s=dur,
                        mute=(out_t > 0),
                    )
            cursor += hi - lo

        elif "stacked" in step:
            st = step["stacked"]
            base = s.vtracks[st["base"][0] - 1][st["base"][1] - 1]
            cut = s.vtracks[st["cut_in"][0] - 1][st["cut_in"][1] - 1]
            dur = base["end"] - base["start"]
            draft.add_video_segment(
                track_idx=0,
                path=base["path"],
                target_start_s=cursor,
                src_in_s=base["in"],
                dur_s=dur,
                mute=False,
            )
            for a_s, a_e in st["cut_in_ranges"]:
                fs, fe = float(a_s), min(float(a_e), dur)
                cut_dur = fe - fs
                if cut_dur <= 0:
                    continue
                src_in = cut["in"] + (base["start"] + fs - cut["start"])
                draft.add_video_segment(
                    track_idx=1,
                    path=cut["path"],
                    target_start_s=cursor + fs,
                    src_in_s=max(0.0, src_in),
                    dur_s=cut_dur,
                    mute=True,
                )
            cursor += dur

        else:
            secs = s.sections()
            if "interleave" in step:
                clips = interleave_blocks(secs[step["interleave"][0]], secs[step["interleave"][1]], int(step.get("min_run", 3)))
            else:
                clips = secs[int(step["section"])]
                if step.get("order", "by_camera_time") == "by_camera_time":
                    clips = by_camera_time(clips)
            for c in clips:
                dur = c["end"] - c["start"]
                if dur <= 0:
                    continue
                draft.add_video_segment(
                    track_idx=0,
                    path=c["path"],
                    target_start_s=cursor,
                    src_in_s=c["in"],
                    dur_s=dur,
                    mute=False,
                )
                cursor += dur

        if not no_markers and cursor > sec_start:
            draft.add_section_marker(sec_start, min(3.0, cursor - sec_start), label, colour)

    # Reserve 2 empty audio tracks for Music 1 & Music 2
    draft.ensure_audio_tracks(2)
    drafts_root = os.path.expanduser(drafts_dir_override or P.get("out_drafts_dir") or find_capcut_drafts_dir())
    out_dir = draft.save(drafts_root, register=register)

    if P.get("out_sections"):
        os.makedirs(os.path.dirname(os.path.abspath(P["out_sections"])), exist_ok=True)
        with open(P["out_sections"], "w", encoding="utf-8") as f:
            json.dump(section_marks, f, ensure_ascii=False, indent=2)

    print(f"Built CapCut Doc Edit: {out_dir}")
    print(f"  {len(section_marks)} sections, {cursor / 60:.1f} min ({cursor:.1f} s), {w}x{h} @ {fps:g}fps")
    if untimed:
        print(f"  NOTE: {len(untimed)} clip(s) had no capture_times entry and sorted last in their section")


def main() -> None:
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    cmd = sys.argv[1]
    if cmd == "sections":
        cmd_sections(sys.argv[2], sys.argv[3:])
    elif cmd == "build":
        ap = argparse.ArgumentParser()
        ap.add_argument("plan")
        ap.add_argument("drafts_dir", nargs="?", default=None)
        ap.add_argument("--register", action="store_true")
        ap.add_argument("--no-markers", action="store_true")
        args = ap.parse_args(sys.argv[2:])
        cmd_build(args.plan, args.drafts_dir, args.register, args.no_markers)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
