#!/usr/bin/env python3
"""Measure an editor's culling style from CapCut stringout drafts, a cull plan.json, or a legacy .prproj.

Usage:
  python3 cull_style.py <capcut_drafts_dir_or_plan_or_prproj> <inventory.json> <out_dir> [--stringouts Morning,Reception,Evening]

Writes to out_dir:
  selects.json     (every select: seq, track, path, start, inn, dur, out)
  their_plan.json  (the cull in plan form, for compare_cull.py)
Prints per moment: kept/clips, median/p10/p90 select lengths, head & tail trims, and ordering fit.
"""
import json
import os
import statistics as st
import subprocess
import sys
from collections import Counter

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CULL_SCRIPTS = os.path.abspath(os.path.join(SCRIPT_DIR, "..", "..", "culling-wedding-footage", "scripts"))
if CULL_SCRIPTS not in sys.path:
    sys.path.insert(0, CULL_SCRIPTS)

if len(sys.argv) < 4:
    sys.exit(__doc__)

proj, inv_path, out = sys.argv[1:4]
names = (
    sys.argv[sys.argv.index("--stringouts") + 1]
    if "--stringouts" in sys.argv
    else "Morning,Reception,Evening"
).split(",")
skills = os.path.join(SCRIPT_DIR, "..", "..")
os.makedirs(out, exist_ok=True)
inv = json.load(open(inv_path, encoding="utf-8"))
moment = lambda p: (inv.get(p) or {}).get("moment") or os.path.basename(os.path.dirname(p))

sel = []
lab = {}

if os.path.isfile(proj) and proj.lower().endswith(".json"):
    # Direct plan.json (sequences) or single CapCut draft_content.json
    data = json.load(open(proj, encoding="utf-8"))
    if "sequences" in data:
        for sq in data["sequences"]:
            t_cur = 0.0
            for sec in sq.get("sections", []):
                for c in sec.get("clips", []):
                    dur = float(c["out"]) - float(c["in"])
                    sel.append(dict(seq=sq["name"], track=int(c.get("track", 1)), path=c["path"], start=t_cur, inn=float(c["in"]), dur=dur, out=float(c["out"])))
                    lab[c["path"]] = sec.get("colour", "Iris")
                    t_cur += dur
    else:
        from capcut_draft import dump_capcut_draft

        d = dump_capcut_draft(proj)
        for t in d["tracks"]:
            if t["type"] == "video":
                for i in t["items"]:
                    if i.get("path"):
                        dur = i["end"] - i["start"]
                        sel.append(dict(seq=d["name"], track=t["index"] + 1, path=i["path"], start=i["start"], inn=i["in"], dur=dur, out=i["in"] + dur))

elif os.path.isdir(proj):
    # CapCut drafts folder containing Morning/, Reception/, Evening/ (or single draft dir)
    from capcut_draft import dump_capcut_draft

    if os.path.exists(os.path.join(proj, "draft_content.json")) or os.path.exists(os.path.join(proj, "draft_info.json")):
        cand_list = [(os.path.basename(os.path.abspath(proj)), proj)]
    else:
        cand_list = []
        for n in names:
            for variant in (n, f"{n} - AI", f"{n} - Claude"):
                cand = os.path.join(proj, variant)
                if os.path.isdir(cand):
                    cand_list.append((n, cand))
                    break
    for seq_name, ddir in cand_list:
        d = dump_capcut_draft(ddir, os.path.join(out, f"dump_{seq_name}.json"))
        for t in d["tracks"]:
            if t["type"] == "video":
                for i in t["items"]:
                    if i.get("path"):
                        dur = i["end"] - i["start"]
                        sel.append(dict(seq=seq_name, track=t["index"] + 1, path=i["path"], start=i["start"], inn=i["in"], dur=dur, out=i["in"] + dur))
            elif t["type"] == "text":
                for i in t["items"]:
                    if i.get("label"):
                        lab[i.get("name", "")] = i["label"]

else:
    # Legacy Premiere .prproj
    dump = os.path.join(skills, "building-wedding-multicam", "scripts", "prproj_dump.py")
    labels = os.path.join(skills, "culling-wedding-footage", "scripts", "master_labels.py")
    for n in names:
        j = os.path.join(out, f"dump_{n}.json")
        subprocess.run([sys.executable, "-I", dump, proj, n, j], check=True, capture_output=True)
        for t in json.load(open(j, encoding="utf-8"))["tracks"]:
            if t["type"] == "video":
                for i in t["items"]:
                    if i.get("path"):
                        dur = i["end"] - i["start"]
                        sel.append(dict(seq=n, track=t["index"] + 1, path=i["path"], start=i["start"], inn=i["in"], dur=dur, out=i["in"] + dur))
    subprocess.run([sys.executable, "-I", labels, proj, os.path.join(out, "labels.json")], check=True, capture_output=True)
    lab = json.load(open(os.path.join(out, "labels.json"), encoding="utf-8"))

json.dump(sel, open(os.path.join(out, "selects.json"), "w", encoding="utf-8"), indent=0, ensure_ascii=False)

seq_names = list(dict.fromkeys(r["seq"] for r in sel))
plan = {"sequences": []}
for n in seq_names:
    secs = []
    for r in sorted((r for r in sel if r["seq"] == n), key=lambda r: (r["start"], r["track"])):
        m = moment(r["path"])
        if not secs or secs[-1]["name"] != m:
            secs.append({"name": m, "colour": lab.get(r["path"]) or lab.get(m) or "Yellow", "clips": []})
        c = {"path": r["path"], "in": r["inn"], "out": r["out"]}
        if r["track"] > 1:
            c["track"] = r["track"]
        secs[-1]["clips"].append(c)
    plan["sequences"].append({"name": n, "sections": secs})
json.dump(plan, open(os.path.join(out, "their_plan.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)

raw = Counter(moment(p) for p in inv)
pct = lambda xs, q: sorted(xs)[min(len(xs) - 1, int(q * len(xs)))]
inversions = lambda ks: sum(a > b for i, a in enumerate(ks) for b in ks[i + 1 :])
order_name = order_time = 0
print(f"{'stringout':10s} {'moment':24s} kept/clips   median  p10  p90  head tail  colour")
for sq in plan["sequences"]:
    for s in sq["sections"]:
        ps = list(dict.fromkeys(c["path"] for c in s["clips"]))
        lens = [c["out"] - c["in"] for c in s["clips"]]
        heads = [c["in"] for c in s["clips"]]
        tails = [inv[c["path"]]["dur"] - c["out"] for c in s["clips"] if c["path"] in inv]
        cols = s["colour"]
        order_name += inversions([os.path.basename(p) for p in ps])
        order_time += inversions([(inv.get(p) or {}).get("ct") or "" for p in ps])
        print(
            f"{sq['name']:10s} {s['name']:24s} {len(ps):3d}/{raw.get(s['name'], len(ps)):<4d}  "
            f"{st.median(lens):6.1f} {pct(lens, .1):4.1f} {pct(lens, .9):4.1f}  {st.median(heads):4.1f} "
            f"{st.median(tails) if tails else 0:4.1f}  {cols}"
        )
if sel:
    alll = [r["out"] - r["inn"] for r in sel]
    print(f"\n{len(sel)} selects from {len({r['path'] for r in sel})} clips; median {st.median(alll):.1f} s, p10 {pct(alll, .1):.1f}, p90 {pct(alll, .9):.1f}")
    print(f"clip order: {order_name} pairs out of filename order, {order_time} out of capture order ({'filename' if order_name <= order_time else 'capture'} order fits better)")
