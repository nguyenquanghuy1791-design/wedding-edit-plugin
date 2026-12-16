---
name: building-wedding-multicam
description: >-
  Use when cutting a wedding ceremony or speeches (lễ cưới, phát biểu) multicam for CapCut Desktop,
  auto-syncing multi-camera footage and lavalier/recorder audio into a CapCut timeline, switching
  camera angles and cleanest microphones, or auditing multicam cut pacing.
---

# Building wedding multicams (CapCut Desktop)

Turn raw multi-camera Ceremony or Speeches footage + external microphones (lavs, handhelds, board recorders) into a **ready-to-finish CapCut Desktop multicam draft** — built to **80–90%** so the editor only polishes the final 10–20%.

Unlike Premiere Pro, CapCut Desktop has no FCP7 `<multiclip>` nest and encrypts saved drafts on v6+/v9+. This CapCut-optimized workflow solves both cleanly:
1. **`sync_multicam.py`** auto-syncs all raw camera angles and audio recorders by audio cross-correlation directly into `nest.json` (no manual syncing in CapCut first!).
2. **`build_multicam_capcut.py --mode stacked`** puts the switched active cuts on **V1**, keeps every full synced reference angle on **V2..Vn** (disabled / `visible: false`, muted) so you can re-switch any cut inside CapCut with a split + `V` key, and puts every external mic on its own synced Audio track with clean gain levels (`gain_db`) and fade-out.

Scripts live in `~/.gemini/config/plugins/wedding-edit/skills/building-wedding-multicam/scripts/`. `frames.py` and `sync_offset.py` live in `~/.gemini/config/plugins/wedding-edit/skills/building-wedding-doc-edits/scripts/`.

## House style

Read `~/.gemini/config/wedding-edit-style.md` (fallback `~/.claude/wedding-edit-style.md`) before Step 1. Its pacing, camera roles, and audio habits override the defaults below.

## Steps

1. **Sync angles & mics into `nest.json`:**
   - **Recommended for CapCut (from raw folder):**
     `python3 sync_multicam.py <ceremony_or_speeches_folder> nest.json --max-lag 180 --name Ceremony`
     Checks every camera file and WAV/MP3/M4A against the reference track by audio cross-correlation and writes `nest.json`. Verify correlation scores (`corr >= 0.15` for clean sync; re-run with larger `--max-lag` if cameras started >3 min apart).
   - **Or from an unencrypted CapCut draft / legacy `.prproj`:** `python3 capcut_dump.py <draft_or_prproj> nest.json`.
   - *Done when* every video angle and every mic track is synced and mapped to its camera/person.
2. **Prepare audio transcripts & camera motion (background):**
   - Extra recorders outside the folder: verify offset with `sync_offset.py` against two mics (agree within 1 frame) and write `extra_sources.json` (`{"<name>": {"path": "...", "offset": s}}`, source time = nest time + offset).
   - `python3 prep_sources.py nest.json prep/ [--extra extra_sources.json] [--lang auto|vi|en]` → per-mic 16 kHz WAVs, word/line SRT transcripts (use `--lang vi` or `auto` with `ggml-small.bin` for Vietnamese weddings, `en` with `ggml-tiny.en.bin` for English), and 0.5 s RMS levels.
   - `python3 motion_scan.py nest.json motion.json` → camera shift per angle every 0.1 s.
3. **Survey every camera angle** with `frames.py media <angle_video> sheet_aN.jpg --start 0 --end <dur> --step 15 --offset <start_offset>` so you know what each operated camera frames over time, which angle is the static wide, and where people block lenses. *Done when* each section has a speaker angle, listener angle, and wide.
4. **Write `plan.json`:**
   ```json
   {
     "video": [{"start": 12.0, "end": 21.5, "angle": 0}],
     "audio": [{"mic": "Officiant_Lav", "start": 12.0, "end": 1020.0, "gain_db": 0.0}],
     "tail": [{"file": "/abs/confetti.MP4", "src_in": 2.0, "dur": 14.0, "track": 1, "start": 0.0, "audio": true, "gain_db": 0.0}],
     "sections": [{"name": "Processional", "start": 12.0, "colour": "Cerulean"}],
     "fade_out_s": 2.0
   }
   ```
   All timestamps in `nest.json` seconds. `video` cuts are contiguous from start to end.
5. **Check the plan:**
   - Contiguous cuts; average hold 7–15 s; every mic switch in a speech gap.
   - `motion_scan.py check plan.json motion.json --threshold 8 --allow <processional_range>` reports 0; inspect every `--threshold 3` flag to confirm it's a deliberate slow move.
   - Review `plan_sheet.py` contact sheets + processional frames by eye.
   - *Done when* all checks pass.
6. **Build & verify CapCut draft:**
   ```bash
   python3 build_multicam_capcut.py plan.json nest.json [drafts_dir] \
     --name "Ceremony - AI" --fps 25 --mode stacked --register
   python3 build_multicam_capcut.py check plan.json "<created_draft_dir>"
   ```
   - Use `--mode stacked` (default) so V1 has the switched cut and V2..Vn hold disabled synced reference angles for 1-click re-switching in CapCut, or `--mode flat` for a minimal V1-only timeline.
   - Close CapCut Desktop before using `--register`, then reopen CapCut to edit.
7. **Save plans beside the project:** `<Edit folder>/AI ceremony plan.json` and `AI ceremony nest.json` (used later by `building-wedding-doc-edits` for the ceremony tail/signing slice and by `compare_cuts.py`).
8. **Report** shot count, angle shares, mic routing, CapCut draft path, and remind the editor that colour grading / audio noise-reduction / voice isolation should be applied in CapCut after reviewing playback.

## Ceremony cutting rules

- **Starts** at the call to stand (or start of procession/lễ); **ends** with the kiss and applause, followed by a short **tail** from loose camera files (signing, confetti exit with camera sound, fade out).
- **Camera roles:** angle facing the speaker carries longer holds; second operated camera covers listener reactions (e.g. groom's face during bride's vows) in shorter holds; static wide marks section turns (~10%).
- **Processional:** fastest stretch (~5 s shots); aisle camera inserts 2–3 s. **Hold the groom's face when he first sees the bride.**
- **Readings:** angle seeing the reader carries it.
- **Kiss:** angle showing both faces held, then quick guest applause and wide.

## Speeches cutting rules

- **Starts** with the introduction; **ends** after final toast and applause (nothing cut between speakers).
- **Camera roles per speaker:** speaker angle carries 65–75%; second operated camera stays on the couple for reactions (~2 per minute, 5–7 s on punchlines & emotional beats); room wide for intros, standing up, big laughs, applause.
- **Hold to the speech:** sincere speeches hold ~15 s; joke-heavy speeches cut to room wide on big laughs (~8 s).
- **Toasts:** ~5 s shots, wide, short shot of couple raising glasses.

## Audio rules

External lav and recorder tracks carry the ceremony/speeches; camera scratch audio is muted except on the ceremony tail.

| Situation | Default |
|---|---|
| Ceremony | Officiant mic + groom lav **open together** throughout (groom ~-5 dB under officiant). Reader's lav **alone** during readings |
| Bride (un-mic'd) | Comes through groom's lav — lift volume only during her written vows |
| Speeches | Handheld/board recorder **alone** at one flat level when every speaker uses it; lavs only where missing |
| Processional music | Whichever source is cleanest |
| Mic switch points | Always in a speech gap, never mid-sentence |

## Picture cuts

- **Cut on content and rhythm:** audio runs continuously underneath, so picture cuts land naturally mid-sentence too.
- **Cut away from camera moves** and return only once settled. Fast whips (>8 px/frame) never stay on screen; slow deliberate pushes onto a speaker are fine.

## CapCut Gotchas

| Symptom | Fix |
|---|---|
| `sync_multicam.py` shows low correlation (`corr < 0.1`) | Increase `--max-lag` (e.g. `--max-lag 600` if cameras started 5–10 min apart) or specify `--ref` as the loudest room/camera mic |
| Re-switching an angle inside CapCut | In `--mode stacked`, all angles stay synced on V2..Vn with visibility off (`visible: false`). Split the desired range on V2/V3 and press `V` to enable it over V1 |
| Vietnamese speech transcription garbled | Download `ggml-small.bin` (multilingual) to `~/.cache/whisper/` and run `prep_sources.py ... --lang vi` |
| Processional full of motion warnings | Operators deliberately follow the walk; inspect those shots visually with `plan_sheet.py` |
