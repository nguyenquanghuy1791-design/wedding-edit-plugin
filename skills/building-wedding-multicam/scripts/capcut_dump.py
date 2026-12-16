#!/usr/bin/env python3
"""Dump a CapCut draft's tracks into the normalized wedding-edit-skills JSON schema.

Usage:
  python3 capcut_dump.py <capcut_draft_dir_or_json> <out.json>
  python3 capcut_dump.py <project.prproj> <sequence_name> <out.json>   (legacy Premiere fallback)

Output JSON:
  {"name": "...", "fps": 25.0, "duration": 123.4,
   "tracks": [{"type": "video"|"audio"|"text", "index": 0,
               "items": [{"start", "end", "in", "path", "name", "volume_db", "visible"}]}]}
"""
import os
import subprocess
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CULL_SCRIPTS = os.path.abspath(os.path.join(SCRIPT_DIR, "..", "..", "culling-wedding-footage", "scripts"))
if CULL_SCRIPTS not in sys.path:
    sys.path.insert(0, CULL_SCRIPTS)

from capcut_draft import dump_capcut_draft


def main() -> None:
    if len(sys.argv) < 3:
        sys.exit(__doc__)

    # Legacy .prproj fallback
    if sys.argv[1].lower().endswith(".prproj"):
        prproj_script = os.path.join(SCRIPT_DIR, "prproj_dump.py")
        subprocess.run([sys.executable, "-I", prproj_script, *sys.argv[1:]], check=True)
        return

    draft_path, out_json = sys.argv[1], sys.argv[2]
    data = dump_capcut_draft(draft_path, out_json)
    for t in data["tracks"]:
        if t["items"]:
            names = sorted({(i.get("name") or "?") for i in t["items"]})
            print(f"{t['type']} {t['index'] + 1}: {len(t['items'])} items  {', '.join(names)[:150]}")


if __name__ == "__main__":
    main()
