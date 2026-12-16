# Wedding edit house style (CapCut Desktop)

This file tells the CapCut wedding edit skills how you cut. It lives at `~/.gemini/config/wedding-edit-style.md`, outside the skills directory, so updates never overwrite it. Anything written here overrides the skills' defaults.

You can edit it by hand, or ask Antigravity to "learn my edit style" from a wedding you've already cut.

## CapCut Preferences

- **CapCut drafts folder:** auto-detected from `~/Movies/CapCut/User Data/Projects/com.lveditor.draft/root_meta_info.json` (or set `CAPCUT_DRAFTS_DIR`).
- **Default aspect ratio:** `16:9` (use `--aspect 9:16` for vertical Reels/TikTok cuts).
- **Default FPS:** `25` (or `30` / `auto` from source camera).
- **Multicam build mode:** `stacked` (switched active cuts on V1 + disabled synced reference angles on V2..Vn for easy re-switching with the `V` key).

## Culling

Stringouts: `Morning - AI`, `Reception - AI`, `Evening - AI`, one section per moment folder in day order, 2 s gap between sections, colour-coded section banner markers on the top Text track. Clips inside a section run in filename order.

| Moment | Clips kept | Typical select |
|---|---|---|
| Venue Est, Pre Ceremony, guests arriving | 10-55% (fewer when there are lots) | 2.5-4.5 s |
| Bride Prep, Groom Prep | 35-50% | 4.7 s |
| Ceremony Est, Group Photos, Breakfast Est | 45-75% | 3-4 s |
| Reception Guests, Portraits, Breakfast Guests | 30-80% | 4-6 s |
| Evening Portraits, first looks, Confetti | 30-40% | 6 s |
| Evening Guests, Dancing | 90-100% | 4.5-6 s |
| First dance | every angle, whole, stacked | whole |

Selects overall: median 4.6 s, most between 3 and 9 s. Trims: ~1.7 s off the start, ~2.7 s off the end.

Section banner colours (every section gets one, and neighbouring sections never share):

```json
{"colour_habits": {"Groom Prep": "Tan", "Portraits": "Rose", "Evening Portraits": "Rose", "Dancing": "Yellow", "Aerial": "Violet", "Flycam": "Violet"}}
```

## Ceremony and speeches

- Ceremony: speaker-facing camera carries longer holds; second operated camera covers listener reactions in shorter holds; wide angle at section changes (~10%). Average hold 7-15 s.
- Processional: fastest stretch (~5 s shots). Always hold the groom's face when he first sees the bride.
- Never hold on a camera repositioning whip (>8 px/frame).
- Audio: officiant mic + groom's lav open together (groom ~-5 dB under); bride's vows lifted on groom's lav.
- Speeches: handheld/board recorder alone at one flat level when every speaker uses it; speaker angle ~65-75%, couple reactions ~2/min (5-7 s each).

## Doc edit

- Full wedding day chronologically from stringouts, with 2 empty Audio tracks reserved for `Music 1` & `Music 2`.
- Ceremony & speeches excluded except signing + confetti exit slice.
- First dance: wide angle on V1 with continuous audio; close angle cut-ins on V2 on the beat (~every 10 s while couple is alone, longer holds once guests join).
