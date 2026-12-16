---
name: culling-wedding-footage
description: >-
  Use when culling a wedding's raw footage into selects for CapCut Desktop (macOS/Windows),
  building Morning, Reception and Evening (or Sáng, Tiệc, Tối) stringout CapCut drafts from
  moment folders, adding colour-coded section banners, or comparing a cull against a finished edit.
---

# Culling wedding footage (CapCut Desktop)

Cull every moment folder of a wedding (`Bride Prep`, `Group Photos`, `Dancing`, `Rước Dâu`, `Gia Tiên`, `Tiệc Cưới`…) into **native CapCut Desktop draft stringouts** — one draft per part of the day (`Morning - AI`, `Reception - AI`, `Evening - AI`). Each stringout puts selects back to back on V1 separated by gaps, stacks multi-angle key moments on V2+, and adds a colour-coded **Section Marker text track** on top so every moment is immediately visible on CapCut's timeline.

You build the cull to **80–90%**: the editor opens the drafts in CapCut Desktop and finishes the last 10–20%. **Never overwrite or modify existing CapCut drafts.** Ceremony and speeches are multicams (`building-wedding-multicam`), not culled here.

Scripts live in `~/.gemini/config/plugins/wedding-edit/skills/culling-wedding-footage/scripts/`. Run each with `python3 <script>` and no arguments for usage.

## House style

Read `~/.gemini/config/wedding-edit-style.md` (fallback `~/.claude/wedding-edit-style.md`) before Step 1. Its keep rates, select lengths, section colours, and habits override the defaults below. If no style file exists yet, let the editor know `learning-edit-style` can build one from a past wedding, then proceed with the defaults if they prefer.

## Steps

Tell the editor upfront: a full wedding takes 1–3 hours, mostly in the background (motion scan + contact sheets). **Close CapCut Desktop before using `--register`** so CapCut doesn't overwrite `root_meta_info.json` on exit.

1. **Inventory:** Run `inventory.py <wedding_folder> inventory.json`.
   - Supports both English folders (`Morning/<moment>`, `Reception/<moment>`, `Evening/<moment>`, `Aerial/` or `Drone/`) and Vietnamese folders (`Sáng/<moment>`, `Lễ/<moment>`, `Tiệc/<moment>`, `Tối/<moment>`, `Flycam/`).
   - If raw footage is still in camera folders, ask the editor to sort clips into moment folders first (or pass `--from-draft <unencrypted_capcut_draft>` / `--from-project <file.prproj>` to recover moments from an older edit).
   - *Done when* every moment has its clips listed.
2. **Motion scan (background):** `file_motion.py inventory.json motion.json --jobs 4` (camera shift every 0.1 s via FFmpeg `vidstabdetect`; ~15 min per 250 clips).
3. **Generate contact sheets (one sequential background run):** `cull_strips.py "inventory.json:<Moment>" - sheets/<moment> --frames 8` (one row per clip, capture order, timestamps on every frame). Run moments one after another on the same drive — never saturate one external drive with parallel FFmpeg strip jobs.
4. **Cull each moment** as its sheets finish: inspect every sheet, pull single high-res frames with `ffmpeg` where a sheet is ambiguous, and decide per clip: drop, or keep `(in, out)` following the rules below. For large weddings, fan out one subagent per part of the day (`Morning`, `Reception`, `Evening`) to read sheets and write its part of the plan.
5. **Write `plan.json`:**
   ```json
   {
     "sequences": [
       {
         "name": "Morning",
         "sections": [
           {
             "name": "Bride Prep",
             "colour": "Purple",
             "clips": [{"path": "/abs/path/clip.MP4", "in": 1.5, "out": 6.8}]
           }
         ]
       }
     ]
   }
   ```
   Times are seconds in source media; sections in chronological day order; clips in filename order. Stack secondary angles of key moments (e.g. First Dance) with `"track": 2, "at": <seconds after V1 start>` (the CapCut builder automatically mutes V2+ scratch audio to prevent echo).
6. **Validate plan:** `check_plan.py plan.json inventory.json motion.json`. *Done when* 0 problems, keep rates sit in target ranges (or deviations are justified), and motion-edge warnings have been inspected.
7. **Build CapCut stringout drafts:**
   ```bash
   python3 build_stringout_capcut.py plan.json [drafts_dir] \
     --suffix " - AI" --gap 2 --fps 25 --aspect auto --register
   ```
   - Omit `drafts_dir` to auto-detect the editor's active CapCut drafts folder from `root_meta_info.json` (e.g. external SSD like `/Volumes/.../CapCut Drafts` or `~/Movies/CapCut/User Data/Projects/com.lveditor.draft`).
   - Use `--aspect 9:16` for vertical wedding Reels/TikTok stringouts, or `16:9` / `auto` for widescreen.
   - `--register` backs up `root_meta_info.json.bak` and registers the new drafts so they appear immediately on reopening CapCut Desktop.
   - Add `--also-xml xml/` if the editor also wants FCP7 XML backups.
8. **Verify visually:** Run `frames.py draft "<draft_dir>" verify_morning.jpg --every 30` (from `building-wedding-doc-edits/scripts/frames.py`) and inspect the contact sheet to confirm clips, trims, and track order.
9. **Save the plan** beside the wedding project as `<Edit folder>/AI cull plan.json` (used later by `building-wedding-doc-edits` directly and by `compare_cull.py`).
10. **Report** keep counts per section, aspect/FPS used, draft paths, judgement calls, and remind the editor to reopen CapCut Desktop to see the new `... - AI` projects.

## What to keep

- **Faces and emotion:** laughs, hugs, reactions, tears, hair/makeup close-ups. Candid beats posed.
- **Prep is the morning around the couple, not a dressing checklist.** Groom Prep: arriving, venue coming alive, casual laughs, one tie/buttonhole shot, rings. Bride Prep: robes, details, hair/makeup, gifts, laughs, walking out. Drop mid-dressing awkwardness, staged photographer setups, and duplicate detail takes.
- **Clean details** (dress, shoes, rings, invitations, flowers, venue): 2–4 s each, sharpest take only.
- **Establishing shots** of each location; in empty venue shots, keep the window where something moves through.
- **Aerials / Flycam:** only where the venue is clearly the subject; long head trims on reveals.
- **Key moments long or whole:** first dance (whole, every angle stacked), first look, couple's entrance (every angle), confetti, fireworks, outfit change, long hugs: 15 s to full clip. Cake cut: one clean angle, ~10 s.
- **Performers stay** (live music, sax, DJ, MC); staff laying tables or serving drinks go.
- **Long takes: split at peaks** (physical contact: hug, kiss, dip, forehead touch).
- **Group photos:** one static wide per posed line-up (~4 s); walk-towards-camera ends as front row reaches lens.
- **Dancing and evening guests:** nearly everything (88–100% of clips).

## What to drop

- **Obstruction:** soft head/shoulder blocking ~1/3+ of frame over the subject for the whole clip. If it clears, keep the clear window. Soft foreground framing at the edge and telephoto candids shot past shoulders are fine.
- **Duplicates:** several takes of one subject → keep one (cleanest, tightest, most alive). Main camera usually beats second camera on the same beat.
- **Other cameras on the same beat:** posed portraits covered by 2–3 cameras are duplicates — keep the best angle. Keep second camera only when it shows different people or a meaningfully different shot size. Remember camera clocks can drift 2–7 minutes.
- **Nothing happening:** empty wides with no subject, backs of heads, long locked-off wides.
- **Unflattering:** half-dressed, wiping nose, mid-bite/drink, staring awkwardly into lens.
- **Behind the scenes:** staff working, photographer's staged poses during prep/arch (1 at most).
- **Vertical clips in a 16:9 edit** (or vice versa unless building a `9:16` Reels stringout).
- **False starts:** 1–3 s aborted takes immediately before the real take.
- **Technical flaws:** soft focus, blown exposure, wandering handheld camera.

## Trimming ranges

- **One select per clip** (long takes yield 2–4), median ~5 s (p10 3 s, p90 9–15 s).
- **In:** when action begins, foreground clears, and camera settles (head trims ~1.7 s; 5–9 s on portraits & drone reveals).
- **Out:** before subject turns away, obstruction enters, someone takes a bite/drink, or camera pans off (tail trims ~2.7 s).
- **Deliberate moves stay** (tilt, slider, rack focus); accidental whips/reframes go.

## Keep rate guide (clips kept / raw clips)

| Moment | Rate |
|---|---|
| Venue Est, Pre Ceremony, Morning/Ceremony Guests | 10–55% (lower end when 25+ clips) |
| Bride Prep, Groom Prep | 35–50% |
| Ceremony Est, Group Photos, Breakfast Est | 45–75% |
| Reception Guests, Portraits, Breakfast Guests | 30–80% |
| Evening Portraits, First Looks, Confetti, Add-on activities | 30–40% |
| Evening Guests, Dancing, Fireworks, Outfit Change | 90–100% |

## CapCut section banners & colours

- Order: `Morning` (Aerial → Venue Est → Bride Prep → Groom Prep → Guests → Ceremony Est → Pre Ceremony); `Reception` (Aerial → Confetti → Reception Guests → Group Photos → Portraits → Breakfast Est → Breakfast Guests); `Evening` (First Dance → Evening Portraits → Evening Guests → Dancing). Vietnamese weddings follow natural chronological order (`Flycam → Nhà Gái / Nhà Trai → Rước Dâu → Gia Tiên → Tiệc Cưới → After Party`).
- CapCut Desktop does not have Premiere's per-clip colour labels, so `build_stringout_capcut.py` puts colour-coded `[Section Name]` banners on the top Text track (hide or delete that track before final export!).
- **Every section gets a colour; neighbouring sections never share one.** Defaults: `Groom Prep: Tan`, `Portraits: Rose`, `Dancing: Yellow`, `Aerial/Flycam: Violet`. Never use `Iris`. Supported colours: `Violet`, `Caribbean`, `Lavender`, `Cerulean`, `Forest`, `Rose`, `Mango`, `Purple`, `Blue`, `Teal`, `Magenta`, `Tan`, `Green`, `Brown`, `Yellow`.

## CapCut Gotchas

| Symptom | Fix |
|---|---|
| New drafts don't appear in CapCut Home | Close CapCut **before** running `--register`, then reopen CapCut. Or verify `CAPCUT_DRAFTS_DIR` matches CapCut Settings → Draft → Save to |
| CapCut v6+/v9+ encrypted `draft_content.json` | CapCut encrypts drafts once you save them inside the app. Keep `AI cull plan.json` beside the project so `building-wedding-doc-edits` and `compare_cull.py` always have plaintext timing |
| Filmstrips take minutes per moment | VideoToolbox hardware-decodes HEVC & 8-bit H.264; 10-bit H.264 decodes in software. Always run one `cull_strips.py` process at a time |
