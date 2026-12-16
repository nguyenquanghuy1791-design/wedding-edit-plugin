#!/usr/bin/env python3
"""Contact sheets from SOURCE media (CapCut draft, FCP XML sequence, or single media file).

  python3 frames.py draft <capcut_draft_dir_or_json> <out.jpg> [--every 60] [--tracks 1,2] [--start 0] [--end N]
      Frame of the top visible clip every N seconds of a CapCut draft, labelled time/track/file.
  python3 frames.py sequence <exported.xml> <out.jpg> [--every 60] [--tracks 1,2] [--start 0] [--end N]
      Frame of the top visible clip every N seconds of an FCP XML sequence.
  python3 frames.py media <file> <out.jpg> --start S --end E --step N [--offset O]
      One file sampled at timeline times; the source time is t - O (for a synced angle).
"""
import argparse
import os
import subprocess
import sys
import tempfile
import urllib.parse
import xml.etree.ElementTree as ET

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CULL_SCRIPTS = os.path.abspath(os.path.join(SCRIPT_DIR, "..", "..", "culling-wedding-footage", "scripts"))
if CULL_SCRIPTS not in sys.path:
    sys.path.insert(0, CULL_SCRIPTS)

if len(sys.argv) == 1:
    print(__doc__)
    sys.exit(1)


def grab(path, src_t, label, out):
    safe_label = label.replace(":", "\\:").replace("'", "")
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-ss",
            f"{max(src_t, 0):.2f}",
            "-i",
            path,
            "-frames:v",
            "1",
            "-vf",
            f"scale=320:-2,drawtext=text='{safe_label}':fontcolor=yellow:fontsize=14:x=4:y=4:box=1:boxcolor=black@0.6,format=yuvj420p",
            out,
        ],
        check=True,
    )


def tile(files, out, cols=6):
    files = [f for f in files if os.path.exists(f)]
    if not files:
        sys.exit("No frames extracted")
    args = sum((["-i", f] for f in files), [])
    lay = "|".join(f"{(i % cols) * 320}_{(i // cols) * 180}" for i in range(len(files)))
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            *args,
            "-filter_complex",
            f"xstack=inputs={len(files)}:layout={lay}:fill=black",
            out,
        ],
        check=True,
    )
    print(out, len(files), "frames")


p = argparse.ArgumentParser()
p.add_argument("mode", choices=["draft", "sequence", "media"])
p.add_argument("src")
p.add_argument("out")
p.add_argument("--every", type=float, default=60)
p.add_argument("--tracks")
p.add_argument("--start", type=float, default=0)
p.add_argument("--end", type=float)
p.add_argument("--step", type=float, default=4)
p.add_argument("--offset", type=float, default=0)
a = p.parse_args()
tmp = tempfile.mkdtemp(prefix="frames-")
shots = []

if a.mode in ("draft", "sequence"):
    want = {int(x) for x in a.tracks.split(",")} if a.tracks else None
    clips = []
    if a.mode == "draft":
        from capcut_draft import dump_capcut_draft

        dump = dump_capcut_draft(a.src)
        for tr in dump["tracks"]:
            if tr["type"] != "video":
                continue
            ti = tr["index"] + 1
            if want and ti not in want:
                continue
            for it in tr["items"]:
                if it.get("path") and it.get("visible", True):
                    clips.append((ti, float(it["start"]), float(it["end"]), float(it.get("in", 0.0)), it["path"], it.get("name", "")))
    else:
        seq = ET.parse(a.src).getroot().find(".//sequence")
        fps = int(seq.findtext("rate/timebase"))
        paths = {
            f.get("id"): urllib.parse.unquote(f.findtext("pathurl").replace("file://localhost", ""))
            for f in seq.iter("file")
            if f.findtext("pathurl")
        }
        for ti, t in enumerate(seq.find("media/video").findall("track"), 1):
            if want and ti not in want:
                continue
            for c in t.findall("clipitem"):
                fid = c.find("file").get("id") if c.find("file") is not None else None
                if fid in paths and int(c.findtext("start")) >= 0:
                    clips.append(
                        (
                            ti,
                            int(c.findtext("start")) / fps,
                            int(c.findtext("end")) / fps,
                            int(c.findtext("in")) / fps,
                            paths[fid],
                            c.findtext("name"),
                        )
                    )
    end = a.end or max(c[2] for c in clips)
    t = a.start + a.every / 2
    while t < end:
        hit = sorted((c for c in clips if c[1] <= t < c[2]), key=lambda c: -c[0])
        if hit:
            ti, st, _, i, path, name = hit[0]
            out = os.path.join(tmp, f"{len(shots):03d}.jpg")
            grab(path, i + t - st, f"{int(t) // 60}m{int(t) % 60:02d} V{ti} {name}", out)
            shots.append(out)
        t += a.every
else:
    t = a.start
    while t <= a.end:
        out = os.path.join(tmp, f"{len(shots):03d}.jpg")
        grab(a.src, t - a.offset, f"{os.path.basename(a.src)} t={t:g}", out)
        shots.append(out)
        t += a.step
tile(shots, a.out)
