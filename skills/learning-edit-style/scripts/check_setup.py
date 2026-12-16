#!/usr/bin/env python3
"""Check this machine has what the CapCut wedding edit skills need, before the first real job.

Usage:
  python3 check_setup.py

Checks:
- Python 3.9+
- CapCut Desktop app (/Applications/CapCut.app) & CapCut drafts directory
- ffmpeg & ffprobe + vidstab filter (camera-motion scans) + VideoToolbox HW decode
- whisper-cli & whisper model (optional; only for Ceremony & Speeches transcripts)
- House style file (~/.gemini/config/wedding-edit-style.md)
"""
import os
import platform
import shutil
import subprocess
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CULL_SCRIPTS = os.path.abspath(os.path.join(SCRIPT_DIR, "..", "..", "culling-wedding-footage", "scripts"))
if CULL_SCRIPTS not in sys.path:
    sys.path.insert(0, CULL_SCRIPTS)

from capcut_draft import find_capcut_drafts_dir, find_root_meta_path

ok = True


def line(good, what, fix=""):
    global ok
    ok &= good or fix.startswith("optional")
    print(("  ok   " if good else "  --   ") + what + ("" if good else f"  ->  {fix}"))


def run(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True).stdout
    except OSError:
        return ""


line(sys.version_info >= (3, 9), f"Python {platform.python_version()}", "install Python 3.9 or newer")

capcut_app = "/Applications/CapCut.app"
capcut_ver = ""
if os.path.exists(capcut_app):
    capcut_ver = run("/usr/libexec/PlistBuddy", "-c", "Print :CFBundleShortVersionString", f"{capcut_app}/Contents/Info.plist").strip()
line(os.path.exists(capcut_app), f"CapCut Desktop {capcut_ver or '(macOS)'}".strip(), "install CapCut Desktop from capcut.com")

drafts_dir = find_capcut_drafts_dir()
line(os.path.isdir(drafts_dir), f"CapCut drafts folder: {drafts_dir}", "open CapCut once or set CAPCUT_DRAFTS_DIR")
rmp = find_root_meta_path()
line(bool(rmp), f"CapCut registry (root_meta_info.json)", "optional: drafts can still be copied into CapCut's draft folder")

for tool in ("ffmpeg", "ffprobe"):
    line(bool(shutil.which(tool)), tool, "install ffmpeg (macOS: brew install ffmpeg or static binary in ~/.local/bin)")
filters = run("ffmpeg", "-hide_banner", "-filters")
line("vidstabdetect" in filters, "ffmpeg vidstab filter (camera-motion scans)", "install an ffmpeg built with libvidstab (Homebrew ffmpeg includes it)")
hw = run("ffmpeg", "-hide_banner", "-hwaccels")
line("videotoolbox" in hw, "hardware decoding (VideoToolbox)", "optional: without it filmstrips and motion scans decode in software, slower")

line(bool(shutil.which("whisper-cli")), "whisper-cli (ceremony and speeches transcripts)", "optional for culling and doc edits; for multicams: brew install whisper-cpp")
model = os.environ.get("WHISPER_MODEL")
if not model:
    for cand in ("ggml-small.bin", "ggml-base.bin", "ggml-tiny.bin", "ggml-tiny.en.bin"):
        p = os.path.expanduser(f"~/.cache/whisper/{cand}")
        if os.path.exists(p):
            model = p
            break
    model = model or os.path.expanduser("~/.cache/whisper/ggml-small.bin")
line(
    os.path.exists(model),
    f"whisper model {model}",
    "optional for culling/doc edits; download ggml-small.bin (Vietnamese+English) or ggml-tiny.en.bin (English) into ~/.cache/whisper/",
)

style = os.path.expanduser("~/.gemini/config/wedding-edit-style.md")
if not os.path.exists(style) and os.path.exists(os.path.expanduser("~/.claude/wedding-edit-style.md")):
    style = os.path.expanduser("~/.claude/wedding-edit-style.md")
line(
    os.path.exists(style),
    f"house style {style}",
    'optional: ask Antigravity to "learn my edit style" from a finished wedding; defaults used until then',
)

print("\nready" if ok else "\nfix the lines marked -- above")
sys.exit(0 if ok else 1)
