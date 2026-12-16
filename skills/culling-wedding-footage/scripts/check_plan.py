#!/usr/bin/env python3
"""Check a cull plan before building CapCut stringouts.
python3 check_plan.py <plan.json> <inventory.json> [motion.json]

Reports per section: files kept / raw files, select lengths, and problems:
- a clip outside its file, a file from another moment
- colours: unknown section colour, uncoloured (Iris), same colour as the neighbouring section,
  or a house-style colour habit broken (~/.gemini/config/wedding-edit-style.md).
Warnings: more than one select from a file, and (with motion.json) select edges on a fast
camera move (> 8 px/frame in first/last 0.5 s; Dancing & First Dance excepted).
Exit 1 when there are problems.
"""
import json
import os
import statistics as st
import sys

if len(sys.argv) < 3:
    sys.exit(__doc__)

plan, inv = json.load(open(sys.argv[1], encoding="utf-8")), json.load(open(sys.argv[2], encoding="utf-8"))
mo = json.load(open(sys.argv[3], encoding="utf-8")) if len(sys.argv) > 3 else {}
LABELS = {
    "Violet", "Iris", "Caribbean", "Lavender", "Cerulean", "Forest", "Rose", "Mango",
    "Purple", "Blue", "Teal", "Magenta", "Tan", "Green", "Brown", "Yellow",
}
HABIT = {
    "groom prep": "Tan",
    "portraits": "Rose",
    "evening portraits": "Rose",
    "dancing": "Yellow",
    "aerial": "Violet",
    "drone": "Violet",
    "flycam": "Violet",
}

for cand in (
    os.path.expanduser("~/.gemini/config/wedding-edit-style.md"),
    os.path.expanduser("~/.claude/wedding-edit-style.md"),
):
    if os.path.exists(cand):
        for block in open(cand, encoding="utf-8").read().split("```json")[1:]:
            try:
                j = json.loads(block.split("```")[0])
                if "colour_habits" in j:
                    HABIT = {k.lower(): v for k, v in j["colour_habits"].items()}
                    break
            except Exception:
                pass
        break

MOVING_OK = ("dancing", "first dance", "after party", "tiệc tối")
moment = lambda p: inv[p].get("moment") or os.path.basename(os.path.dirname(p))
raw = {}
for p in inv:
    raw.setdefault(moment(p), []).append(p)
problems, warnings, edges = [], [], [0, 0]

for sq in plan["sequences"]:
    print(f"== {sq['name']}")
    prev = None
    for sec in sq["sections"]:
        name, col, clips = sec["name"], sec["colour"], sec["clips"]
        tag = f"{sq['name']}/{name}"
        if col not in LABELS:
            problems.append(f"{tag}: {col!r} is not a supported section colour")
        if col == "Iris":
            problems.append(f"{tag}: Iris is the uncoloured default; every section gets a colour")
        if prev and col == prev:
            problems.append(f"{tag}: same colour as the section before ({col})")
        want = HABIT.get(name.lower())
        if want and col != want:
            problems.append(f"{tag}: house-style colour for {name} is {want}")
        prev = col
        paths = [c["path"] for c in clips]
        for c in clips:
            p, a, b = c["path"], c["in"], c["out"]
            if p not in inv:
                problems.append(f"{tag}: {os.path.basename(p)} not in the inventory")
                continue
            if not 0 <= a < b <= inv[p]["dur"] + 0.05:
                problems.append(f"{tag}: {os.path.basename(p)} {a:.1f}-{b:.1f} outside the file (0-{inv[p]['dur']:.1f})")
            if moment(p) != name and name not in ("Aerial", "Drone", "Flycam"):
                problems.append(f"{tag}: {os.path.basename(p)} belongs to {moment(p)}")
            s = mo.get(p)
            if s and not name.lower().startswith(MOVING_OK):
                for edge, lo, hi in (("opens", a, a + 0.5), ("closes", b - 0.5, b)):
                    pk = max((v for t, v in s if lo <= t < hi), default=0)
                    edges[1] += 1
                    if pk > 8:
                        edges[0] += 1
                        warnings.append(f"{tag}: {os.path.basename(p)} {edge} on a camera move ({pk:.0f} px/frame)")
        dups = {p for p in paths if paths.count(p) > 1}
        if dups:
            warnings.append(f"{tag}: more than one select from {', '.join(sorted(os.path.basename(p) for p in dups))}")
        lens = [c["out"] - c["in"] for c in clips]
        n_raw = len(raw.get(name, [])) or len(paths)
        print(
            f"  {name:24s} {col:9s} {len(set(paths)):3d}/{n_raw:<3d} files ({len(set(paths)) / n_raw:4.0%})  "
            f"median {st.median(lens) if lens else 0:4.1f}s  max {max(lens) if lens else 0:5.1f}s  total {sum(lens):5.0f}s"
        )
print(f"{len(warnings)} warning(s); select edges on a camera move: {edges[0]} of {edges[1]}")
for w in warnings:
    print("  " + w)
print(f"{len(problems)} problem(s)")
for p in problems:
    print("  " + p)
sys.exit(1 if problems else 0)
