---
name: building-wedding-doc-edits
description: >-
  Use when assembling a full-day wedding documentary edit (doc edit) for CapCut Desktop from
  culled stringouts or cull plan.json files, cutting a beat-synced stacked first dance between
  two angles, or ordering multi-camera wedding selects chronologically into one CapCut draft.
---

# Building wedding doc edits (CapCut Desktop)

A doc edit tells the entire wedding day in chronological order from your culled stringouts (`Morning`, `Reception`, `Evening` — or `AI cull plan.json`), with a beat-synced multi-angle First Dance and clean section markers.

`build_doc_edit_capcut.py` reads directly from **plaintext CapCut stringout drafts**, **`AI cull plan.json`**, or legacy FCP7 XML, reorders multi-camera selects using clock-corrected capture times, and outputs one **native CapCut Desktop draft** with:
- Main story cut on **V1** + First Dance / overlay cut-ins on **V2**
- Colour-coded **Section Banner markers** on a top Text track
- **2 empty Audio tracks** reserved for `Music 1` & `Music 2`

Scripts live in `~/.gemini/config/plugins/wedding-edit/skills/building-wedding-doc-edits/scripts/`. See `plan.example.json` in this skill folder for a complete running-order template.

## House style

Read `~/.gemini/config/wedding-edit-style.md` (fallback `~/.claude/wedding-edit-style.md`) before Step 1. Its section order, first-dance pacing, and track layout override the defaults below.

## Steps

1. **Inspect existing reference (if provided):**
   - If the editor provides an unencrypted CapCut reference draft or XML, run `frames.py draft <ref_draft> ref_sheet.jpg --tracks 1,2 --every 60` (or `frames.py sequence ref.xml ...`) and read the contact sheet to note section order, pacing, and what is excluded (e.g., full ceremony/speeches often left out except signing & confetti exit).
   - If the editor's reference CapCut draft is v6+/v9+ encrypted, ask them for a quick summary (or exported rough MP4 to run `frames.py media` on) of their preferred running order.
2. **Confirm scope in one `ask_question` call** (recommended option first):
   - **First dance:** Beat-synced cut (base wide on V1, close cut-ins on V2 — fully automated) vs. both angles stacked uncut for manual switching in CapCut.
   - **Ceremony & speeches:** Exclude full ceremony/speeches (keep only signing & confetti tail) vs. include markers/slices.
   - **Aspect ratio:** `16:9` widescreen (default) vs. `9:16` vertical.
   - **Music tracks:** 2 empty Music tracks + section markers (default) vs. place supplied song files.
3. **Order the wedding day:**
   - Run `capture_times.py scan <media_folder> capture_times.json` to extract camera creation timestamps.
   - Compute camera clock offsets from a synced multi-angle pair (ceremony `nest.json` or stacked first dance) via `capture_times.py offset`.
   - Inspect available stringout sections:
     `python3 build_doc_edit_capcut.py sections <drafts_dir_or_cull_plan.json> Morning Reception Evening`
   - Write `doc_plan.json` (see `plan.example.json` for schema):
     - Default `"order": "by_camera_time"` merges camera bodies chronologically while preserving each camera's cull order.
     - Parallel storylines (Bride Prep & Groom Prep) use `"interleave": [idx_a, idx_b], "min_run": 3`.
     - Aerial/Drone/Flycam sections use `"order": "as_is"`.
     - Ceremony tail (signing + confetti exit) uses `"range": [start_s, end_s]` pointing at the Ceremony CapCut draft.
   - *Done when* camera offsets agree within 1 s and every stringout section is accounted for (included or explicitly excluded).
4. **Cut the First Dance (`stacked` step):**
   - Confirm angle sync with `sync_offset.py <wide_angle> <close_angle>` (must match stringout stack within 1 frame).
   - Sheet both angles every 4 s with `frames.py media` (`--offset` on the later-starting angle) to mark whip-pans, blocked frames, and when guests join the floor.
   - Identify beats on the base audio (via FFmpeg / Python onset scan) and choose clean `cut_in_ranges` in base-clip seconds:
     - **Base angle (wider)** stays on V1 with continuous audio.
     - **Close angle cut-ins** sit on V2 (muted) on the beat: alternate ~every 10 s while couple is alone; hold close angle longer once guests join, dropping to V1 guest wides for 3–8 s between them.
5. **Build the CapCut Doc Edit draft:**
   ```bash
   python3 build_doc_edit_capcut.py build doc_plan.json [drafts_dir] --register
   ```
   - Close CapCut Desktop before `--register`, then reopen CapCut to see the new Doc Edit draft in Projects.
6. **Verify visually & save plan:**
   - Run `frames.py draft "<created_draft_dir>" doc_verify.jpg --every 75` and inspect the sheet to confirm chronological story order and clean First Dance cut-ins.
   - Save `doc_plan.json` beside the wedding project as `<Edit folder>/AI doc edit plan.json`.
   - Report total duration, section markers, track layout (V1 main, V2 cut-ins, Text section banners, 2 empty Music tracks), and remind the editor to hide/delete the Section Markers text track and add music/grade before exporting in CapCut.

## CapCut Gotchas

| Symptom | Fix |
|---|---|
| Two cameras share the same filename prefix (`P1000123`) | Rename files or add a body prefix (`A_`, `B_`) before scanning so `by_camera_time` keeps each camera's order cleanly |
| Stringouts were already opened & re-saved (encrypted) in CapCut v9+ | Point `sources_dir` in `doc_plan.json` directly at `AI cull plan.json` instead of the encrypted draft folder |
| Section marker banners appear in final render | Mute/hide or delete the top `Section Markers` text track in CapCut before exporting |
| `sync_offset.py` misses sync on a long dance | Pass a larger `max_lag_seconds` as the 3rd argument (default is `30`) |
