#!/usr/bin/env python3
"""Every audio source as 16 kHz mono in NEST time (t=0 = nest start), with whisper transcripts and RMS.

  python3 prep_sources.py <nest.json> <out_dir> [--extra extra_sources.json] [--lang auto|vi|en]

nest.json comes from sync_multicam.py (CapCut) or capcut_dump.py.
Writes <name>.wav, <name>_words.srt, <name>_lines.srt, <name>_rms.json (dB per 0.5 s).
Supports both English (ggml-tiny.en.bin) and Vietnamese/multilingual models (ggml-base.bin / ggml-small.bin).
"""
import json
import os
import re
import subprocess
import sys

if len(sys.argv) < 3:
    sys.exit(__doc__)

nest, out = json.load(open(sys.argv[1], encoding="utf-8")), sys.argv[2]
os.makedirs(out, exist_ok=True)

# Prefer WHISPER_MODEL env var, else multilingual ggml-small/base if present, else ggml-tiny.en.bin
M = os.environ.get("WHISPER_MODEL")
if not M:
    for cand in ("ggml-small.bin", "ggml-base.bin", "ggml-tiny.bin", "ggml-tiny.en.bin"):
        p = os.path.expanduser(f"~/.cache/whisper/{cand}")
        if os.path.exists(p):
            M = p
            break
    M = M or os.path.expanduser("~/.cache/whisper/ggml-tiny.en.bin")

lang = sys.argv[sys.argv.index("--lang") + 1] if "--lang" in sys.argv else ("en" if M.endswith(".en.bin") else "auto")

src = {}
for t in nest["tracks"]:
    if t["type"] == "audio" and t["items"]:
        i = t["items"][0]
        src[os.path.splitext(os.path.basename(i["path"]))[0].replace(" ", "_")] = (
            i["path"],
            float(i.get("in", 0.0)) - float(i.get("start", 0.0)),
            float(i["end"]),
        )
if "--extra" in sys.argv:
    for name, x in json.load(open(sys.argv[sys.argv.index("--extra") + 1], encoding="utf-8")).items():
        dur = float(
            subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", x["path"]],
                capture_output=True,
                text=True,
                check=True,
            ).stdout
        )
        src[name] = (x["path"], float(x["offset"]), dur - float(x["offset"]))

for name, (path, off, end) in src.items():
    wav = f"{out}/{name}.wav"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-ss", str(max(off, 0)), "-t", str(end), "-i", path, "-ac", "1", "-ar", "16000", wav],
        check=True,
    )
    for suffix, extra in (("words", ["-ml", "1", "-sow"]), ("lines", [])):
        subprocess.run(
            ["whisper-cli", "-m", M, "-f", wav, "-l", lang, *extra, "-osrt", "-of", f"{out}/{name}_{suffix}"],
            check=True,
            capture_output=True,
        )
    r = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            wav,
            "-af",
            "asetnsamples=8000:p=0,astats=metadata=1:reset=1,ametadata=print:key=lavfi.astats.Overall.RMS_level:file=-",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
    )
    vals = [float(v) if v not in ("-inf", "inf") else -120.0 for v in re.findall(r"RMS_level=(\S+)", r.stdout)]
    json.dump({"window_s": 0.5, "rms_db": vals}, open(f"{out}/{name}_rms.json", "w", encoding="utf-8"))
    print("done", name, flush=True)
