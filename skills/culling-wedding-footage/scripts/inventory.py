#!/usr/bin/env python3
"""List every raw clip of a wedding by part of the day and moment (CapCut & Premiere compatible).

Usage:
  python3 inventory.py <wedding_folder> <out.json> [--from-draft <capcut_draft_dir>] [--from-project <project.prproj>]
  -> {path: {"part", "moment", "dur", "ct", "fps", "w"}}

Supports both standard English folders (Morning/, Reception/, Evening/, Aerial/, Drone/)
and Vietnamese wedding folders (Sáng/, Lễ/, Tiệc/, Tối/, Flycam/, Sang/, Le/, Tiec/, Toi/).
Ceremony / Speeches / Lễ Cưới / Phát Biểu folders are skipped (use building-wedding-multicam).
"""
import glob
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

if len(sys.argv) < 3:
    sys.exit(__doc__)

PART_ALIASES = {
    "Morning": "Morning",
    "Sáng": "Morning",
    "Sang": "Morning",
    "Lễ": "Morning",
    "Le": "Morning",
    "Reception": "Reception",
    "Tiệc": "Reception",
    "Tiec": "Reception",
    "Evening": "Evening",
    "Tối": "Evening",
    "Toi": "Evening",
}
AERIAL_ALIASES = ("Aerial", "Drone", "Flycam")
SKIP_MOMENTS = {"Ceremony", "Speeches", "Lễ Cưới", "Le Cuoi", "Phát Biểu", "Phat Bieu"}
VIDEO_EXTS = (".MP4", ".MOV", ".M4V", ".MKV")

root, out = sys.argv[1], sys.argv[2]
files = []

if "--from-draft" in sys.argv:
    from capcut_draft import dump_capcut_draft

    draft_dir = sys.argv[sys.argv.index("--from-draft") + 1]
    dump = dump_capcut_draft(draft_dir)
    where = {}
    for tr in dump["tracks"]:
        if tr["type"] != "video":
            continue
        for it in tr["items"]:
            path = (it.get("path") or "").replace("\\", "/")
            parts = path.split("/")
            if len(parts) >= 3 and parts[-3] in PART_ALIASES and parts[-2] not in SKIP_MOMENTS:
                where[parts[-1]] = (PART_ALIASES[parts[-3]], parts[-2])
            elif len(parts) >= 2 and parts[-2] in AERIAL_ALIASES:
                where[parts[-1]] = ("Aerial", parts[-2])
    for f in glob.glob(os.path.join(root, "**", "*"), recursive=True):
        if os.path.basename(f) in where:
            files.append((f, *where[os.path.basename(f)]))
    print(f"{len(files)} of {len(where)} clips from CapCut draft matched under {root}")

elif "--from-project" in sys.argv:
    import gzip
    import re

    proj = sys.argv[sys.argv.index("--from-project") + 1]
    raw = open(proj, "rb").read()
    text = (gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw).decode("utf8", "replace")
    where = {}
    for path in re.findall(r"<(?:ActualMediaFilePath|FilePath)>([^<]*/[^<]+)<", text):
        parts = path.replace("\\", "/").split("/")
        if len(parts) >= 3 and parts[-3] in PART_ALIASES and parts[-2] not in SKIP_MOMENTS:
            where[parts[-1]] = (PART_ALIASES[parts[-3]], parts[-2])
        elif len(parts) >= 2 and parts[-2] in AERIAL_ALIASES:
            where[parts[-1]] = ("Aerial", parts[-2])
    for f in glob.glob(os.path.join(root, "**", "*"), recursive=True):
        if os.path.basename(f) in where:
            files.append((f, *where[os.path.basename(f)]))
    print(f"{len(files)} of {len(where)} clips from project matched under {root}")

if not files:
    for folder_name, canonical_part in PART_ALIASES.items():
        part_dir = os.path.join(root, folder_name)
        if not os.path.isdir(part_dir):
            continue
        for f in glob.glob(os.path.join(part_dir, "*", "*")):
            moment = os.path.basename(os.path.dirname(f))
            if moment not in SKIP_MOMENTS and os.path.isfile(f):
                files.append((f, canonical_part, moment))

if not any(p == "Aerial" for _, p, _ in files):
    for aerial in AERIAL_ALIASES:
        adir = os.path.join(root, aerial)
        if os.path.isdir(adir):
            files += [(f, "Aerial", aerial) for f in glob.glob(os.path.join(adir, "*")) if os.path.isfile(f)]

files = [x for x in files if x[0].upper().endswith(VIDEO_EXTS) and not os.path.basename(x[0]).startswith("._")]


def probe(f):
    j = json.loads(
        subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration:stream=codec_type,r_frame_rate,width:stream_tags=creation_time",
                "-of",
                "json",
                f,
            ],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    )
    v = next(s for s in j["streams"] if s["codec_type"] == "video")
    return dict(dur=float(j["format"]["duration"]), ct=v.get("tags", {}).get("creation_time"), fps=v["r_frame_rate"], w=v["width"])


with ThreadPoolExecutor(8) as ex:
    info = list(ex.map(probe, [f for f, _, _ in files]))
inv = {f: dict(part=p, moment=m, **i) for (f, p, m), i in zip(files, info)}
os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
json.dump(inv, open(out, "w", encoding="utf-8"), indent=0, ensure_ascii=False)
n = {}
for x in inv.values():
    n[(x["part"], x["moment"])] = n.get((x["part"], x["moment"]), 0) + 1
for (p, m), c in sorted(n.items()):
    print(f"{p:10s} {m:24s} {c:4d}")
