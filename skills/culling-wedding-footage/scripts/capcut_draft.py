#!/usr/bin/env python3
"""CapCut Desktop (macOS/Windows) draft JSON reader, writer, and registry helper.

Pure Python standard library (zero external pip dependencies).
Generates plaintext CapCut draft folders (`draft_content.json`, `draft_info.json`,
`draft_meta_info.json`, `draft_settings`) using microsecond timestamps and registers
them safely in CapCut's `root_meta_info.json` when requested.

Non-destructive: never modifies existing user drafts; always creates a new draft folder
and backs up `root_meta_info.json` to `root_meta_info.json.bak` before updating it.
"""
from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import time
import uuid
from typing import Any

US = 1_000_000  # CapCut timeline unit: microseconds

DEFAULT_MAC_DRAFTS_DIR = os.path.expanduser(
    "~/Movies/CapCut/User Data/Projects/com.lveditor.draft"
)

COLOUR_HEX = {
    "Violet": "#9B6BFF",
    "Iris": "#7C83FD",
    "Caribbean": "#2EC4B6",
    "Lavender": "#C792EA",
    "Cerulean": "#38BDF8",
    "Forest": "#2E7D32",
    "Rose": "#F472B6",
    "Mango": "#FB923C",
    "Purple": "#A855F7",
    "Blue": "#3B82F6",
    "Teal": "#14B8A6",
    "Magenta": "#EC4899",
    "Tan": "#D2B48C",
    "Green": "#22C55E",
    "Brown": "#A16207",
    "Yellow": "#FACC15",
}


def sec_to_us(seconds: float) -> int:
    return max(0, int(round(float(seconds) * US)))


def us_to_sec(microseconds: int | float) -> float:
    return round(float(microseconds) / US, 3)


def db_to_linear(db: float) -> float:
    if db <= -120:
        return 0.0
    return round(10.0 ** (float(db) / 20.0), 6)


def linear_to_db(val: float) -> float:
    if val <= 0:
        return -120.0
    return round(20.0 * math.log10(float(val)), 2)


def _uid() -> str:
    return str(uuid.uuid4()).upper()


def _hex_to_rgb_norm(hex_color: str) -> list[float]:
    h = hex_color.lstrip("#")
    if len(h) != 6:
        return [1.0, 1.0, 1.0]
    return [round(int(h[i : i + 2], 16) / 255.0, 4) for i in (0, 2, 4)]


def find_root_meta_path() -> str | None:
    env_root = os.environ.get("CAPCUT_ROOT_META")
    if env_root and os.path.exists(env_root):
        return env_root
    p = os.path.join(DEFAULT_MAC_DRAFTS_DIR, "root_meta_info.json")
    return p if os.path.exists(p) else None


def find_capcut_drafts_dir() -> str:
    """Resolve the active CapCut drafts directory (env override -> root_meta_info -> default)."""
    env_dir = os.environ.get("CAPCUT_DRAFTS_DIR")
    if env_dir:
        return os.path.expanduser(env_dir)

    meta_path = find_root_meta_path()
    if meta_path:
        try:
            meta = json.load(open(meta_path, encoding="utf-8"))
            for item in meta.get("all_draft_store", []):
                cand = item.get("draft_root_path")
                if cand and os.path.isdir(cand):
                    return cand
            rp = meta.get("root_path")
            if rp and os.path.isdir(rp):
                return rp
        except Exception:
            pass

    return DEFAULT_MAC_DRAFTS_DIR


_PROBE_CACHE: dict[str, dict[str, Any]] = {}


def probe_media(path: str, fallback_dur: float = 0.0, fallback_w: int = 1920, fallback_h: int = 1080) -> dict[str, Any]:
    """Probe media file with ffprobe; caches results per path."""
    apath = os.path.abspath(path)
    if apath in _PROBE_CACHE:
        return _PROBE_CACHE[apath]

    info = {
        "path": apath,
        "name": os.path.basename(apath),
        "dur": fallback_dur,
        "width": fallback_w,
        "height": fallback_h,
        "fps": 25.0,
        "has_video": True,
        "has_audio": True,
        "audio_streams": [2],
        "sample_rate": 48000,
    }
    if os.path.exists(apath) and shutil.which("ffprobe"):
        try:
            proc = subprocess.run(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-show_streams",
                    "-show_format",
                    "-of",
                    "json",
                    apath,
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            data = json.loads(proc.stdout)
            v = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
            auds = [s for s in data.get("streams", []) if s.get("codec_type") == "audio"]
            dur = float(data.get("format", {}).get("duration") or 0.0)
            if dur <= 0 and v and v.get("duration"):
                dur = float(v["duration"])
            fps = 25.0
            if v and v.get("r_frame_rate") and "/" in str(v["r_frame_rate"]):
                num, den = v["r_frame_rate"].split("/", 1)
                if float(den) > 0:
                    fps = round(float(num) / float(den), 3)
            info.update(
                dur=dur or fallback_dur,
                width=int(v["width"]) if v and v.get("width") else fallback_w,
                height=int(v["height"]) if v and v.get("height") else fallback_h,
                fps=fps,
                has_video=v is not None,
                has_audio=bool(auds),
                audio_streams=[int(a.get("channels", 2)) for a in auds],
                sample_rate=int(auds[0].get("sample_rate", 48000)) if auds else 48000,
            )
        except Exception:
            pass
    elif apath.lower().endswith((".wav", ".mp3", ".m4a", ".aac", ".flac")):
        info["has_video"] = False
        info["has_audio"] = True

    _PROBE_CACHE[apath] = info
    return info


class CapCutDraft:
    """Builder for a valid, plaintext CapCut Desktop draft project."""

    def __init__(
        self,
        name: str,
        width: int = 1920,
        height: int = 1080,
        fps: float = 25.0,
        ratio: str = "original",
    ):
        self.name = name
        self.draft_id = _uid()
        self.width = int(width)
        self.height = int(height)
        self.fps = float(fps)
        self.ratio = ratio
        self.created_us = int(time.time() * US)

        self._materials: dict[str, list[dict[str, Any]]] = {
            "ai_translates": [],
            "audio_balances": [],
            "audio_effects": [],
            "audio_fades": [],
            "audio_track_indexes": [],
            "audios": [],
            "beats": [],
            "canvases": [],
            "chromas": [],
            "color_curves": [],
            "digital_humans": [],
            "drafts": [],
            "effects": [],
            "flowers": [],
            "green_screens": [],
            "handwrites": [],
            "hsl": [],
            "images": [],
            "log_color_wheels": [],
            "loudnesses": [],
            "manual_deformations": [],
            "masks": [],
            "material_animations": [],
            "material_colors": [],
            "multi_language_refs": [],
            "placeholders": [],
            "plugin_effects": [],
            "primary_color_wheels": [],
            "realtime_denoises": [],
            "shapes": [],
            "smart_crops": [],
            "smart_relights": [],
            "sound_channel_mappings": [],
            "speeds": [],
            "stickers": [],
            "tail_leaders": [],
            "text_templates": [],
            "texts": [],
            "time_marks": [],
            "transitions": [],
            "video_effects": [],
            "video_trackings": [],
            "videos": [],
            "vocal_beautifys": [],
            "vocal_separations": [],
        }

        self._video_tracks: list[list[dict[str, Any]]] = []
        self._audio_tracks: list[list[dict[str, Any]]] = []
        self._text_tracks: list[list[dict[str, Any]]] = []
        self._video_mat_by_path: dict[str, dict[str, Any]] = {}
        self._audio_mat_by_path: dict[str, dict[str, Any]] = {}
        self._meta_materials: list[dict[str, Any]] = []
        self._meta_paths_seen: set[str] = set()

    def _ensure_track(self, pool: list[list[dict[str, Any]]], idx: int) -> list[dict[str, Any]]:
        while len(pool) <= idx:
            pool.append([])
        return pool[idx]

    def ensure_audio_tracks(self, count: int) -> None:
        while len(self._audio_tracks) < count:
            self._audio_tracks.append([])

    def _register_meta_material(self, path: str, metetype: str, dur_us: int, width: int = 0, height: int = 0) -> None:
        if path in self._meta_paths_seen:
            return
        self._meta_paths_seen.add(path)
        now_s = int(time.time())
        self._meta_materials.append(
            {
                "create_time": now_s,
                "duration": dur_us,
                "extra_info": os.path.basename(path),
                "file_Path": path,
                "height": height,
                "id": _uid(),
                "import_time": now_s,
                "import_time_ms": now_s * 1000,
                "item_source": 1,
                "md5": "",
                "metetype": metetype,
                "roughcut_time_range": {"duration": -1, "start": -1},
                "sub_time_range": {"duration": -1, "start": -1},
                "type": 0,
                "width": width,
            }
        )

    def _get_or_add_video_material(self, path: str, fallback_dur: float = 0.0) -> dict[str, Any]:
        apath = os.path.abspath(path)
        if apath in self._video_mat_by_path:
            return self._video_mat_by_path[apath]
        info = probe_media(apath, fallback_dur=fallback_dur, fallback_w=self.width, fallback_h=self.height)
        dur_us = sec_to_us(max(info["dur"], fallback_dur, 0.1))
        mat = {
            "audio_fade": None,
            "category_id": "",
            "category_name": "local",
            "check_flag": 63487,
            "crop": {
                "lower_left_x": 0.0,
                "lower_left_y": 1.0,
                "lower_right_x": 1.0,
                "lower_right_y": 1.0,
                "upper_left_x": 0.0,
                "upper_left_y": 0.0,
                "upper_right_x": 1.0,
                "upper_right_y": 0.0,
            },
            "crop_ratio": "free",
            "crop_scale": 1.0,
            "duration": dur_us,
            "extra_type_option": 0,
            "has_audio": info["has_audio"],
            "height": info["height"],
            "id": _uid(),
            "intensifies_audio_path": "",
            "intensifies_path": "",
            "is_ai_generate_content": False,
            "is_unified_beauty_mode": False,
            "local_id": "",
            "local_material_id": _uid(),
            "material_id": "",
            "material_name": info["name"],
            "material_url": "",
            "matting": {"flag": 0, "has_use_quick_brush": False, "has_use_quick_eraser": False, "interactiveTime": [], "path": "", "strokes": []},
            "media_path": "",
            "object_locked": None,
            "origin_material_id": "",
            "path": apath,
            "picture_from": "none",
            "picture_set_category_id": "",
            "picture_set_category_name": "",
            "request_id": "",
            "reverse_intensifies_path": "",
            "reverse_path": "",
            "smart_motion": None,
            "source": 0,
            "source_platform": 0,
            "stable": {"matrix_path": "", "stable_level": 0, "time_range": {"duration": 0, "start": 0}},
            "team_id": "",
            "type": "video",
            "video_algorithm": {"algorithms": [], "deflicker": None, "motion_blur_config": None, "noise_reduction": None, "path": "", "quality_enhance": None, "time_range": None},
            "width": info["width"],
        }
        self._materials["videos"].append(mat)
        self._video_mat_by_path[apath] = mat
        self._register_meta_material(apath, "video", dur_us, info["width"], info["height"])
        return mat

    def _get_or_add_audio_material(self, path: str, fallback_dur: float = 0.0) -> dict[str, Any]:
        apath = os.path.abspath(path)
        if apath in self._audio_mat_by_path:
            return self._audio_mat_by_path[apath]
        info = probe_media(apath, fallback_dur=fallback_dur)
        dur_us = sec_to_us(max(info["dur"], fallback_dur, 0.1))
        mat = {
            "app_id": 0,
            "category_id": "",
            "category_name": "local",
            "check_flag": 1,
            "copyright_limit_type": "none",
            "duration": dur_us,
            "effect_id": "",
            "formula_id": "",
            "id": _uid(),
            "intensifies_path": "",
            "is_ai_clone_tone": False,
            "is_text_edit_overdub": False,
            "is_ugc": False,
            "local_material_id": _uid(),
            "music_id": _uid(),
            "name": info["name"],
            "path": apath,
            "query": "",
            "request_id": "",
            "resource_id": "",
            "search_id": "",
            "source_from": "",
            "source_platform": 0,
            "team_id": "",
            "text_id": "",
            "tone_category_id": "",
            "tone_category_name": "",
            "tone_effect_id": "",
            "tone_effect_name": "",
            "tone_platform": "",
            "tone_second_category_id": "",
            "tone_second_category_name": "",
            "tone_speaker": "",
            "tone_type": "",
            "type": "extract_music",
            "video_id": "",
            "wave_points": [],
        }
        self._materials["audios"].append(mat)
        self._audio_mat_by_path[apath] = mat
        self._register_meta_material(apath, "music", dur_us)
        return mat

    def _make_speed_ref(self, speed: float = 1.0) -> str:
        sid = _uid()
        self._materials["speeds"].append(
            {"curve_speed": None, "id": sid, "mode": 0, "speed": float(speed), "type": "speed"}
        )
        return sid

    def _make_canvas_ref(self) -> str:
        cid = _uid()
        self._materials["canvases"].append(
            {
                "album_image": "",
                "blur": 0.0,
                "color": "",
                "id": cid,
                "image": "",
                "image_id": "",
                "image_name": "",
                "source_platform": 0,
                "team_id": "",
                "type": "canvas_color",
            }
        )
        return cid

    def _make_sound_mapping_ref(self) -> str:
        mid = _uid()
        self._materials["sound_channel_mappings"].append(
            {"audio_channel_mapping": 0, "id": mid, "is_config_open": False, "type": ""}
        )
        return mid

    def _make_vocal_sep_ref(self) -> str:
        vid = _uid()
        self._materials["vocal_separations"].append(
            {"choice": 0, "id": vid, "production_path": "", "removed_sounds": [], "time_range": None, "type": "vocal_separation"}
        )
        return vid

    def _make_audio_fade_ref(self, fade_in_s: float = 0.0, fade_out_s: float = 0.0) -> str | None:
        if fade_in_s <= 0 and fade_out_s <= 0:
            return None
        fid = _uid()
        self._materials["audio_fades"].append(
            {
                "fade_in_duration": sec_to_us(fade_in_s),
                "fade_out_duration": sec_to_us(fade_out_s),
                "fade_type": 0,
                "id": fid,
                "type": "audio_fade",
            }
        )
        return fid

    def add_video_segment(
        self,
        track_idx: int,
        path: str,
        target_start_s: float,
        src_in_s: float,
        dur_s: float,
        volume_db: float = 0.0,
        visible: bool = True,
        mute: bool = False,
        speed: float = 1.0,
        extra_note: str | None = None,
    ) -> dict[str, Any]:
        mat = self._get_or_add_video_material(path, fallback_dur=src_in_s + dur_s)
        refs = [
            self._make_speed_ref(speed),
            self._make_canvas_ref(),
            self._make_sound_mapping_ref(),
            self._make_vocal_sep_ref(),
        ]
        vol = 0.0 if mute else db_to_linear(volume_db)
        seg = {
            "cartoon": False,
            "clip": {
                "alpha": 1.0,
                "flip": {"horizontal": False, "vertical": False},
                "rotation": 0.0,
                "scale": {"x": 1.0, "y": 1.0},
                "transform": {"x": 0.0, "y": 0.0},
            },
            "common_keyframes": [],
            "enable_adjust": True,
            "enable_color_correct_adjust": False,
            "enable_color_curves": True,
            "enable_color_match_adjust": False,
            "enable_color_wheels": True,
            "enable_lut": True,
            "enable_smart_color_adjust": False,
            "extra_material_refs": refs,
            "group_id": "",
            "hdr_settings": {"intensity": 1.0, "mode": 1, "nits": 1000},
            "id": _uid(),
            "intensifies_audio": False,
            "is_placeholder": False,
            "is_tone_modify": False,
            "keyframe_refs": [],
            "last_nonzero_volume": 1.0 if vol == 0.0 else vol,
            "material_id": mat["id"],
            "render_index": track_idx,
            "responsive_layout": {"enable": False, "horizontal_pos_layout": 0, "size_layout": 0, "target_follow": "", "vertical_pos_layout": 0},
            "reverse": False,
            "source_timerange": {"duration": sec_to_us(dur_s * speed), "start": sec_to_us(src_in_s)},
            "speed": float(speed),
            "target_timerange": {"duration": sec_to_us(dur_s), "start": sec_to_us(target_start_s)},
            "template_id": "",
            "template_scene": "default",
            "track_attribute": 0,
            "track_render_index": track_idx,
            "uniform_scale": {"on": True, "value": 1.0},
            "visible": bool(visible),
            "volume": vol,
        }
        if extra_note:
            seg["caption_info"] = {"note": extra_note}
        self._ensure_track(self._video_tracks, track_idx).append(seg)
        return seg

    def add_audio_segment(
        self,
        track_idx: int,
        path: str,
        target_start_s: float,
        src_in_s: float,
        dur_s: float,
        volume_db: float = 0.0,
        fade_in_s: float = 0.0,
        fade_out_s: float = 0.0,
        speed: float = 1.0,
    ) -> dict[str, Any]:
        mat = self._get_or_add_audio_material(path, fallback_dur=src_in_s + dur_s)
        refs = [
            self._make_speed_ref(speed),
            self._make_sound_mapping_ref(),
            self._make_vocal_sep_ref(),
        ]
        fade_ref = self._make_audio_fade_ref(fade_in_s, fade_out_s)
        if fade_ref:
            refs.append(fade_ref)
        vol = db_to_linear(volume_db)
        seg = {
            "cartoon": False,
            "clip": None,
            "common_keyframes": [],
            "enable_adjust": False,
            "enable_color_curves": True,
            "enable_color_wheels": True,
            "enable_lut": False,
            "enable_smart_color_adjust": False,
            "extra_material_refs": refs,
            "group_id": "",
            "id": _uid(),
            "intensifies_audio": False,
            "is_placeholder": False,
            "is_tone_modify": False,
            "keyframe_refs": [],
            "last_nonzero_volume": 1.0 if vol == 0.0 else vol,
            "material_id": mat["id"],
            "render_index": 0,
            "reverse": False,
            "source_timerange": {"duration": sec_to_us(dur_s * speed), "start": sec_to_us(src_in_s)},
            "speed": float(speed),
            "target_timerange": {"duration": sec_to_us(dur_s), "start": sec_to_us(target_start_s)},
            "template_id": "",
            "template_scene": "default",
            "track_attribute": 0,
            "track_render_index": track_idx,
            "visible": True,
            "volume": vol,
        }
        self._ensure_track(self._audio_tracks, track_idx).append(seg)
        return seg

    def add_section_marker(
        self,
        start_s: float,
        dur_s: float,
        label: str,
        colour_name: str = "Yellow",
        track_idx: int = 0,
    ) -> dict[str, Any]:
        """Add a colour-coded section banner on a top text track (CapCut equivalent of colour labels)."""
        hex_col = COLOUR_HEX.get(colour_name, "#FACC15")
        rgb = _hex_to_rgb_norm(hex_col)
        text_id = _uid()
        text_body = f"[{label}]"
        rich_content = json.dumps(
            {
                "styles": [
                    {
                        "fill": {"alpha": 1.0, "content": {"render_type": "solid", "solid": {"alpha": 1.0, "color": [1.0, 1.0, 1.0]}}},
                        "range": [0, len(text_body)],
                        "size": 7.0,
                        "bold": True,
                    }
                ],
                "text": text_body,
            },
            ensure_ascii=False,
        )
        mat = {
            "add_type": 0,
            "alignment": 1,
            "background_alpha": 0.85,
            "background_color": hex_col,
            "background_height": 0.14,
            "background_horizontal_offset": 0.0,
            "background_round_radius": 0.15,
            "background_style": 1,
            "background_vertical_offset": 0.0,
            "background_width": 0.14,
            "bold_width": 0.0,
            "border_alpha": 1.0,
            "border_color": "",
            "border_width": 0.08,
            "check_flag": 7,
            "content": rich_content,
            "font_category_id": "",
            "font_category_name": "",
            "font_id": "",
            "font_name": "",
            "font_path": "",
            "font_resource_id": "",
            "font_size": 7.0,
            "font_source_platform": 0,
            "font_team_id": "",
            "font_title": "none",
            "font_url": "",
            "fonts": [],
            "force_apply_line_max_width": False,
            "global_alpha": 1.0,
            "group_id": "",
            "has_shadow": False,
            "id": text_id,
            "initial_scale": 1.0,
            "is_rich_text": False,
            "italic_degree": 0,
            "ktv_color": "",
            "language": "",
            "layer_weight": 1,
            "letter_spacing": 0.0,
            "line_feed": 1,
            "line_max_width": 0.82,
            "line_spacing": 0.02,
            "name": label,
            "preset_category": "",
            "preset_category_id": "",
            "preset_has_set_alignment": False,
            "preset_id": "",
            "preset_index": 0,
            "preset_name": "",
            "recognize_task_id": "",
            "recognize_type": 0,
            "relevance_segment": [],
            "shadow_alpha": 0.9,
            "shadow_angle": -45.0,
            "shadow_color": "",
            "shadow_distance": 5.0,
            "shadow_point": {"x": 0.6363961030678928, "y": -0.6363961030678928},
            "shadow_smoothing": 0.45,
            "shape_clip_x": False,
            "shape_clip_y": False,
            "style_name": colour_name,
            "sub_type": 0,
            "subtitle_keywords": None,
            "text_alpha": 1.0,
            "text_color": "#FFFFFF",
            "text_curve": None,
            "text_preset_resource_id": "",
            "text_size": 30,
            "text_to_audio_ids": [],
            "tts_auto_update": False,
            "type": "text",
            "typesetting": 0,
            "underline": False,
            "underline_offset": 0.22,
            "underline_width": 0.05,
            "use_effect_default_color": True,
            "words": {"end_time": [], "start_time": [], "text": []},
            "section_colour": colour_name,
            "section_rgb": rgb,
        }
        self._materials["texts"].append(mat)
        seg = {
            "cartoon": False,
            "clip": {
                "alpha": 1.0,
                "flip": {"horizontal": False, "vertical": False},
                "rotation": 0.0,
                "scale": {"x": 1.0, "y": 1.0},
                "transform": {"x": 0.0, "y": 0.82},
            },
            "common_keyframes": [],
            "enable_adjust": False,
            "enable_color_curves": True,
            "enable_color_wheels": True,
            "enable_lut": False,
            "enable_smart_color_adjust": False,
            "extra_material_refs": [],
            "group_id": "",
            "id": _uid(),
            "intensifies_audio": False,
            "is_placeholder": False,
            "is_tone_modify": False,
            "keyframe_refs": [],
            "last_nonzero_volume": 1.0,
            "material_id": text_id,
            "render_index": 14000 + track_idx,
            "reverse": False,
            "source_timerange": None,
            "speed": 1.0,
            "target_timerange": {"duration": sec_to_us(max(dur_s, 0.5)), "start": sec_to_us(start_s)},
            "template_id": "",
            "template_scene": "default",
            "track_attribute": 0,
            "track_render_index": track_idx,
            "uniform_scale": {"on": True, "value": 1.0},
            "visible": True,
            "volume": 1.0,
        }
        self._ensure_track(self._text_tracks, track_idx).append(seg)
        return seg

    def total_duration_us(self) -> int:
        mx = 0
        for pool in (self._video_tracks, self._audio_tracks, self._text_tracks):
            for tr in pool:
                for seg in tr:
                    trng = seg.get("target_timerange") or {}
                    end = int(trng.get("start", 0)) + int(trng.get("duration", 0))
                    if end > mx:
                        mx = end
        return mx

    def to_content_dict(self) -> dict[str, Any]:
        tracks = []
        for idx, segs in enumerate(self._video_tracks):
            tracks.append(
                {
                    "attribute": 0,
                    "flag": 0,
                    "id": _uid(),
                    "is_default_name": True,
                    "name": "",
                    "segments": segs,
                    "type": "video",
                }
            )
        for idx, segs in enumerate(self._text_tracks):
            tracks.append(
                {
                    "attribute": 0,
                    "flag": 0,
                    "id": _uid(),
                    "is_default_name": False,
                    "name": "Section Markers" if idx == 0 else f"Text {idx + 1}",
                    "segments": segs,
                    "type": "text",
                }
            )
        for idx, segs in enumerate(self._audio_tracks):
            tracks.append(
                {
                    "attribute": 0,
                    "flag": 0,
                    "id": _uid(),
                    "is_default_name": True,
                    "name": "",
                    "segments": segs,
                    "type": "audio",
                }
            )

        return {
            "canvas_config": {
                "height": self.height,
                "ratio": self.ratio,
                "width": self.width,
            },
            "color_space": 0,
            "config": {
                "adjust_max_index": 1,
                "attachment_info": [],
                "combination_max_index": 1,
                "export_range": None,
                "extract_audio_last_index": 1,
                "lyrics_recognition_id": "",
                "lyrics_sync": True,
                "lyrics_taskinfo": [],
                "maintrack_adsorb": False,
                "material_save_mode": 0,
                "multi_language_current": "none",
                "multi_language_list": [],
                "multi_language_main": "none",
                "multi_language_mode": "none",
                "original_sound_last_index": 1,
                "record_audio_last_index": 1,
                "sticker_max_index": 1,
                "subtitle_keywords_config": None,
                "subtitle_recognition_id": "",
                "subtitle_sync": True,
                "subtitle_taskinfo": [],
                "system_font_list": [],
                "video_mute": False,
                "zoom_info_params": None,
            },
            "cover": None,
            "create_time": self.created_us,
            "duration": self.total_duration_us(),
            "extra_info": None,
            "fps": self.fps,
            "free_render_index_mode_on": False,
            "group_container": None,
            "id": self.draft_id,
            "keyframe_graph_list": [],
            "keyframes": {
                "adjusts": [],
                "audios": [],
                "effects": [],
                "filters": [],
                "handwrites": [],
                "stickers": [],
                "texts": [],
                "videos": [],
            },
            "last_modified_platform": {
                "app_id": 359289,
                "app_source": "cc",
                "app_version": "5.9.0",
                "device_id": "",
                "hard_disk_id": "",
                "mac_address": "",
                "os": "mac",
                "os_version": "15.0",
            },
            "materials": self._materials,
            "mutable_config": None,
            "name": self.name,
            "new_version": "110.0.0",
            "platform": {
                "app_id": 359289,
                "app_source": "cc",
                "app_version": "5.9.0",
                "device_id": "",
                "hard_disk_id": "",
                "mac_address": "",
                "os": "mac",
                "os_version": "15.0",
            },
            "relationships": [],
            "render_index_track_mode_on": False,
            "retouch_cover": None,
            "source": "default",
            "static_cover_image_path": "",
            "time_marks": None,
            "tracks": tracks,
            "update_time": int(time.time() * US),
            "version": 360000,
        }

    def to_meta_dict(self, draft_dir: str) -> dict[str, Any]:
        root_dir = os.path.dirname(os.path.abspath(draft_dir))
        now_us = int(time.time() * US)
        return {
            "cloud_package_completed_time": "",
            "draft_cloud_capcut_purchase_info": "",
            "draft_cloud_last_action_download": False,
            "draft_cloud_materials": [],
            "draft_cloud_purchase_info": "",
            "draft_cloud_template_id": "",
            "draft_cloud_tutorial_info": "",
            "draft_cloud_videocut_purchase_info": "",
            "draft_cover": "draft_cover.jpg",
            "draft_deeplink_url": "",
            "draft_enterprise_info": {
                "draft_enterprise_extra": "",
                "draft_enterprise_id": "",
                "draft_enterprise_name": "",
                "enterprise_material": [],
            },
            "draft_fold_path": os.path.abspath(draft_dir),
            "draft_id": self.draft_id,
            "draft_is_ai_packaging_used": False,
            "draft_is_ai_shorts": False,
            "draft_is_ai_translate": False,
            "draft_is_article_video_draft": False,
            "draft_is_from_deeplink": "false",
            "draft_is_invisible": False,
            "draft_materials": [
                {"type": 0, "value": self._meta_materials},
                {"type": 1, "value": []},
                {"type": 2, "value": []},
                {"type": 3, "value": []},
                {"type": 6, "value": []},
                {"type": 7, "value": []},
                {"type": 8, "value": []},
            ],
            "draft_materials_copied_info": [],
            "draft_name": self.name,
            "draft_new_version": "",
            "draft_removable_storage_device": "",
            "draft_root_path": root_dir,
            "draft_segment_extra_info": [],
            "draft_timeline_materials_size_": 0,
            "draft_type": "",
            "tm_draft_cloud_completed": "",
            "tm_draft_cloud_modified": 0,
            "tm_draft_create": self.created_us,
            "tm_draft_modified": now_us,
            "tm_draft_removed": 0,
            "tm_duration": self.total_duration_us(),
        }

    def save(
        self,
        drafts_root: str,
        register: bool = False,
        root_meta_path: str | None = None,
    ) -> str:
        """Write the CapCut draft folder cleanly (never overwriting an existing folder)."""
        os.makedirs(drafts_root, exist_ok=True)
        safe_name = self.name.replace("/", "-").replace(":", "-")
        draft_dir = os.path.join(drafts_root, safe_name)
        if os.path.exists(draft_dir):
            suffix = 2
            while os.path.exists(f"{draft_dir} ({suffix})"):
                suffix += 1
            draft_dir = f"{draft_dir} ({suffix})"
            self.name = os.path.basename(draft_dir)
        os.makedirs(draft_dir, exist_ok=True)

        content = self.to_content_dict()
        meta = self.to_meta_dict(draft_dir)

        content_path = os.path.join(draft_dir, "draft_content.json")
        info_path = os.path.join(draft_dir, "draft_info.json")
        meta_path = os.path.join(draft_dir, "draft_meta_info.json")
        settings_path = os.path.join(draft_dir, "draft_settings")

        with open(content_path, "w", encoding="utf-8") as f:
            json.dump(content, f, ensure_ascii=False, indent=2)
        # macOS CapCut builds often check draft_info.json as well as draft_content.json
        with open(info_path, "w", encoding="utf-8") as f:
            json.dump(content, f, ensure_ascii=False, indent=2)
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)
        with open(settings_path, "w", encoding="utf-8") as f:
            f.write("[General]\ncloud_last_modify_platform=mac\n")

        if register:
            rmp = root_meta_path or find_root_meta_path()
            if rmp and os.path.exists(rmp):
                register_in_root_meta(rmp, draft_dir, self.name, self.draft_id, self.total_duration_us())

        return draft_dir


def register_in_root_meta(
    root_meta_path: str,
    draft_dir: str,
    draft_name: str,
    draft_id: str,
    duration_us: int,
) -> None:
    """Safely prepend a new draft entry to CapCut's root_meta_info.json (with .bak backup)."""
    shutil.copy2(root_meta_path, root_meta_path + ".bak")
    data = json.load(open(root_meta_path, encoding="utf-8"))
    now_us = int(time.time() * US)
    abs_dir = os.path.abspath(draft_dir)
    entry = {
        "cloud_draft_cover": False,
        "cloud_draft_sync": False,
        "draft_cloud_last_action_download": False,
        "draft_cloud_purchase_info": "",
        "draft_cloud_template_id": "",
        "draft_cloud_tutorial_info": "",
        "draft_cloud_videocut_purchase_info": "",
        "draft_cover": os.path.join(abs_dir, "draft_cover.jpg"),
        "draft_fold_path": abs_dir,
        "draft_id": draft_id,
        "draft_is_ai_shorts": False,
        "draft_is_cloud_temp_draft": False,
        "draft_is_infinite_canvas_draft": False,
        "draft_is_invisible": False,
        "draft_is_pippit_draft": False,
        "draft_is_web_article_video": False,
        "draft_json_file": os.path.join(abs_dir, "draft_content.json"),
        "draft_name": draft_name,
        "draft_new_version": "110.0.0",
        "draft_root_path": os.path.dirname(abs_dir),
        "draft_timeline_materials_size": 0,
        "draft_type": "",
        "draft_web_article_video_enter_from": "",
        "streaming_edit_draft_ready": True,
        "tm_draft_cloud_completed": "",
        "tm_draft_cloud_entry_id": -1,
        "tm_draft_cloud_modified": 0,
        "tm_draft_cloud_parent_entry_id": -1,
        "tm_draft_cloud_space_id": -1,
        "tm_draft_cloud_user_id": -1,
        "tm_draft_create": now_us,
        "tm_draft_modified": now_us,
        "tm_draft_removed": 0,
        "tm_duration": duration_us,
    }
    store = data.setdefault("all_draft_store", [])
    store = [x for x in store if x.get("draft_fold_path") != abs_dir]
    store.insert(0, entry)
    data["all_draft_store"] = store
    data["draft_ids"] = int(data.get("draft_ids", len(store))) + 1
    with open(root_meta_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)


def _locate_draft_json(path_or_dir: str) -> str:
    if os.path.isfile(path_or_dir):
        return path_or_dir
    for fn in ("draft_content.json", "draft_info.json"):
        p = os.path.join(path_or_dir, fn)
        if os.path.exists(p):
            return p
    raise FileNotFoundError(f"No draft_content.json or draft_info.json found in {path_or_dir}")


def dump_capcut_draft(draft_path: str, out_json: str | None = None) -> dict[str, Any]:
    """Read a plaintext CapCut draft into the normalized wedding-edit-skills dump schema."""
    jp = _locate_draft_json(draft_path)
    raw = open(jp, "rb").read()
    stripped = raw.lstrip()
    if not stripped.startswith(b"{"):
        raise RuntimeError(
            f"CapCut draft {jp} is stored in CapCut v6+/v9+ encrypted format and cannot be parsed directly. "
            "Use an unencrypted draft generated by these scripts, a saved plan.json (--from-plan), "
            "or sync directly from raw camera/audio folders with sync_multicam.py."
        )

    data = json.loads(raw.decode("utf-8"))
    mats = data.get("materials", {})
    by_id: dict[str, dict[str, Any]] = {}
    for cat in ("videos", "audios", "texts"):
        for m in mats.get(cat, []) or []:
            if m.get("id"):
                by_id[m["id"]] = m

    out_tracks = []
    v_idx = 0
    a_idx = 0
    t_idx = 0
    for tr in data.get("tracks", []):
        ttype = tr.get("type")
        if ttype not in ("video", "audio", "text"):
            continue
        if ttype == "video":
            idx = v_idx
            v_idx += 1
        elif ttype == "audio":
            idx = a_idx
            a_idx += 1
        else:
            idx = t_idx
            t_idx += 1

        items = []
        for seg in tr.get("segments", []):
            tgt = seg.get("target_timerange") or {}
            src = seg.get("source_timerange") or {}
            start_s = us_to_sec(tgt.get("start", 0))
            dur_s = us_to_sec(tgt.get("duration", 0))
            end_s = round(start_s + dur_s, 3)
            in_s = us_to_sec(src.get("start", 0))
            mat = by_id.get(seg.get("material_id", ""), {})
            rec: dict[str, Any] = {
                "start": start_s,
                "end": end_s,
                "in": in_s,
                "name": mat.get("material_name") or mat.get("name") or os.path.basename(mat.get("path", "")),
                "visible": seg.get("visible", True),
                "volume_db": linear_to_db(seg.get("volume", 1.0)),
            }
            if mat.get("path"):
                rec["path"] = mat["path"]
            if mat.get("section_colour"):
                rec["label"] = mat["section_colour"]
            if not seg.get("visible", True):
                rec["disabled"] = True
            items.append(rec)
        items.sort(key=lambda r: r["start"])
        out_tracks.append({"type": ttype, "index": idx, "items": items})

    dump = {
        "name": data.get("name") or os.path.basename(os.path.dirname(os.path.abspath(jp))),
        "fps": data.get("fps", 25.0),
        "duration": us_to_sec(data.get("duration", 0)),
        "tracks": out_tracks,
    }
    if out_json:
        os.makedirs(os.path.dirname(os.path.abspath(out_json)), exist_ok=True)
        with open(out_json, "w", encoding="utf-8") as f:
            json.dump(dump, f, ensure_ascii=False, indent=1)
    return dump
