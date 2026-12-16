---
name: learning-edit-style
description: >-
  Use when setting up the CapCut wedding edit skills on a machine ("check my setup"),
  learning an editor's culling, ceremony, speeches or doc-edit style from a past wedding,
  writing ~/.gemini/config/wedding-edit-style.md, or blind-testing culling accuracy before
  editing a live wedding in CapCut Desktop.
---

# Learning an editor's style (CapCut Desktop)

The culling, multicam, and doc-edit skills ship with sensible wedding filmmaking defaults. This skill checks your macOS/CapCut environment, measures your personal editing taste from a finished wedding, saves it to `~/.gemini/config/wedding-edit-style.md` (outside the skill folders so updates never overwrite it), and proves accuracy with a blind test.

Scripts live in `~/.gemini/config/plugins/wedding-edit/skills/learning-edit-style/scripts/`. Template: `~/.gemini/config/plugins/wedding-edit/skills/learning-edit-style/house-style.example.md`.

## Steps

1. **Check setup:** Run `python3 ~/.gemini/config/plugins/wedding-edit/skills/learning-edit-style/scripts/check_setup.py`.
   - Verifies Python 3.9+, CapCut Desktop (`/Applications/CapCut.app`), active CapCut drafts directory (`root_meta_info.json` / `CAPCUT_DRAFTS_DIR`), `ffmpeg` + `ffprobe` + `vidstabdetect` + VideoToolbox, optional `whisper-cli` + whisper model (`ggml-small.bin` for Vietnamese+English or `ggml-tiny.en.bin` for English), and `~/.gemini/config/wedding-edit-style.md`.
   - No Premiere MCP server is required for CapCut Desktop.
   - Help the editor fix anything marked `--` that their workflow needs (culling & doc edits do not require whisper).
2. **Pick the reference wedding** with `ask_question`:
   - Ask for a past wedding with raw footage still reachable, plus either:
     - **Option A (best):** Unencrypted CapCut stringout drafts (or an earlier `AI cull plan.json` / edited plaintext draft / `.prproj`), **OR**
     - **Option B (CapCut v6+/v9+ encrypted drafts):** Because CapCut Desktop v6+/v9+ encrypts drafts once saved inside the app, if the editor's past project is encrypted, ask for a brief walkthrough of their preferred keep rates, clip lengths, and sample exported clip/rough cut (which you can inspect with `frames.py media`), OR start from an AI cull draft and refine the style profile iteratively after their feedback!
3. **Measure the cull (when plaintext drafts / `plan.json` / `.prproj` are available):**
   - Run `inventory.py <wedding_folder> inventory.json`.
   - Run `cull_style.py <drafts_dir_or_plan_or_prproj> inventory.json style/`. It outputs `selects.json`, `their_plan.json`, and prints per-moment keep rates, median/p10/p90 lengths, head/tail trims, and filename vs. capture order fit.
   - Generate green-boxed comparison strips: `cull_strips.py "inventory.json:<Moment>" style/selects.json sheets/<moment>` and inspect what the editor kept vs. dropped to capture qualitative taste rules.
4. **Measure ceremony, speeches & doc edit (if supplied):**
   - Dump unencrypted multicam drafts via `capcut_dump.py` and compare shot lengths, angle shares, and open mics with `compare_cuts.py`.
   - Note doc-edit running order, what gets excluded, aspect ratio (`16:9` vs `9:16`), and first-dance pacing.
5. **Write the house style file:**
   - Copy `house-style.example.md` to `~/.gemini/config/wedding-edit-style.md` and replace every measured metric & habit.
   - Keep the ```json `{"colour_habits": {...}}` ``` block intact (`check_plan.py` reads it).
   - Leave unmeasured sections at defaults. Show the editor the file and refine until they approve it.
6. **Blind test one part of the day (when `style/selects.json` exists):**
   - Launch a subagent with ONLY the `culling-wedding-footage` skill, `inventory.json`, and the raw media for one part (e.g. `Reception`), explicitly forbidding it from reading `style/` or `their_plan.json`.
   - Score its `blind_plan.json` with `compare_cull.py blind_plan.json style/selects.json inventory.json`.
   - Recall well above chance on portraits, guests, and group photos plus IoU ≥ 0.5 confirms the style file works. Fold any consistent misses back into `~/.gemini/config/wedding-edit-style.md`.
7. **Report & recommend next step:**
   - Show the measured style summary, setup status, and recommended rollout order: **Culling → Ceremony/Speeches Multicam → Doc Edit**.

## What the metrics mean

- **Recall:** share of the editor's kept clips that the blind cull also kept. Always judge next to **Chance** (keeping everything gets 100% recall).
- **Overlap (IoU):** intersection-over-union of kept `(in, out)` ranges on shared clips (`>= 0.6` is tight; `< 0.4` means trim rules need tuning).
- Candid moments (prep, guests) naturally score lower than structured moments (dancing, portraits, group photos, key moments).
