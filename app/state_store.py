from __future__ import annotations

import copy
import hashlib
import json
import os
import platform
import queue
import random
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from .position_reliability import evaluate_position_reliability, format_skip_log
from .media_metadata import VISUAL_SIZES, media_aspect, midinsert_eligible


PLAYBACK_STATUSES = {"playing", "paused", "stopped"}
VISUAL_MODES = {"album_cover", "image", "video"}
VISUAL_ASPECTS = {"1:1", "3:4", "4:3", "2:3", "9:16", "9:19.5"}
VISUAL_FRAMES = {"none", "light", "dark"}
RIGHT_BG_VARIANTS = {"dark", "bright"}
BG_FILL_MODES = {"analogous", "contrast"}
AMBIENT_MEDIA_TYPES = {"image", "video"}
DISPLAY_MODES = {"now_playing", "promotion", "store_event", "ambient"}
SNOWMAN_DEFAULTS = {"enabled": False, "position": "divider", "size": "standard", "interval": 75}
CONFIG_FIELDS = {
    "source_mode",
    "transition_ms",
    "non_music_hourly_max_percent",
    "auto_insert_enabled",
    "insert_min_interval_minutes",
    "visual_mode",
    "visual_url",
    "visual_aspect",
    "visual_size",
    "visual_frame",
    "visual_bg_conflict_threshold",
    "right_bg_variant",
    "bg_fill_mode",
    "fullscreen_fit_threshold",
    "insert_min_song_seconds",
    "insert_at_percent",
    "insert_hold_seconds",
    "midinsert_enabled",
    "duration_min_seconds",
    "duration_max_seconds",
    "ambient_media_url",
    "ambient_media_type",
}
CONTENT_FIELDS = {
    "artist_notice": {
        "eyebrow",
        "date_label",
        "time_label",
        "venue",
        "city",
        "footer",
    },
    "promotion": {
        "kind",
        "eyebrow",
        "title",
        "details",
        "callout",
        "footer",
        "image_url",
        "media_url",
        "media_type",
    },
    "store_event": {
        "kind",
        "eyebrow",
        "title",
        "details",
        "callout",
        "footer",
        "image_url",
        "media_url",
        "media_type",
    },
}
TRACK_STRING_FIELDS = {
    "id",
    "title",
    "artist",
    "album",
    "cover_url",
    "app_name",
    "source_track_id",
    "position_accuracy",
}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _track_id(track: dict[str, Any]) -> str:
    raw = "|".join(
        str(track.get(key, "")).strip().lower()
        for key in ("title", "artist", "album")
    )
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def initial_state() -> dict[str, Any]:
    now = _utc_now()
    return {
        "schema_version": "1.4",
        "revision": 1,
        "updated_at": now,
        "track": {
            "id": "mock-001",
            "title": "Subterranean Homesick Alien",
            "artist": "Radiohead",
            "album": "OK Computer",
            "cover_url": "",
            "app_name": "Mock Player",
            "source_track_id": "mock-001",
            "playback_status": "playing",
            "is_playing": True,
            "position": 102.0,
            "duration": 267.0,
            "position_accuracy": "simulated",
        },
        "display": {
            "mode": "now_playing",
            "control_mode": "auto",
            "active_insert": None,
            "artist_event_id": None,
            "display_item_id": None,
            "display_item_name": "",
            "insert_source": None,
            "insert_ends_at": None,
            "insert_duration_seconds": None,
            "matched_artist": "",
            "transition": "idle",
            "midinsert_active": False,
            "midinsert_media_id": None,
            "midinsert_media_url": "",
            "midinsert_media_type": "image",
            "midinsert_aspect": "1:1",
            "midinsert_size": "medium",
            "midinsert_ends_at": None,
        },
        "content": {
            "artist_notice": {
                "eyebrow": "ARTIST IN TOWN",
                "date_label": "SEP 12",
                "time_label": "20:00",
                "venue": "HOU LIVE",
                "city": "SHENZHEN",
                "footer": "UPCOMING PERFORMANCE · VERIFIED LISTING",
            },
            "promotion": {
                "kind": "bean",
                "eyebrow": "NEW BEAN · CURRENT ROTATION",
                "title": "Ethiopia\nGuji",
                "details": "JASMINE · BERGAMOT\nBLACK TEA · HONEY",
                "callout": "Available on filter",
                "footer": "ASK THE BARISTA · WHILE AVAILABLE",
                "image_url": "",
            },
            "store_event": {
                "kind": "event",
                "eyebrow": "AT CORD",
                "title": "STORE EVENT",
                "details": "",
                "callout": "",
                "footer": "CORD COFFEE",
                "image_url": "",
            },
        },
        "config": {
            "source_mode": "mock",
            "transition_ms": 750,
            "non_music_hourly_max_percent": 10,
            "auto_insert_enabled": True,
            "insert_min_interval_minutes": 20,
            "visual_mode": "album_cover",
            "visual_url": "",
            "visual_aspect": "1:1",
            "visual_size": "medium",
            "visual_frame": "none",
            "visual_bg_conflict_threshold": 0.15,
            "right_bg_variant": "dark",
            "bg_fill_mode": "analogous",
            "fullscreen_fit_threshold": 0.05,
            "insert_min_song_seconds": 240,
            "insert_at_percent": 50,
            "insert_hold_seconds": 20,
            "midinsert_enabled": False,
            "duration_min_seconds": 30,
            "duration_max_seconds": 1800,
            "ambient_media_url": "/media/filter-coffee-menu-01.png",
            "ambient_media_type": "image",
            "christmas_logo_enabled": False,
            "snowman": SNOWMAN_DEFAULTS.copy(),
        },
        "system": {
            "connection": "ok",
            "source": "mock",
            "platform": platform.system().lower(),
            "message": "Mock data source is active.",
            "started_at": now,
        },
    }


class StateValidationError(ValueError):
    pass


def _updated_snowman_config(config: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(patch, dict):
        raise StateValidationError("snowman update must be a JSON object")
    unknown = set(patch) - SNOWMAN_DEFAULTS.keys()
    if unknown:
        raise StateValidationError(f"unknown snowman fields: {', '.join(sorted(unknown))}")

    updated = {**config, **patch}
    if not isinstance(updated["enabled"], bool):
        raise StateValidationError("snowman enabled must be a boolean")
    if updated["position"] not in ("divider", "center"):
        raise StateValidationError("snowman position must be divider or center")
    if updated["size"] not in ("small", "standard", "large"):
        raise StateValidationError("snowman size must be small, standard, or large")
    interval = updated["interval"]
    if type(interval) is not int or interval not in (45, 75, 120):
        raise StateValidationError("snowman interval must be 45, 75, or 120 seconds")
    return updated


def _updated_config(config: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(patch, dict):
        raise StateValidationError("config update must be a JSON object")
    unknown = set(patch) - CONFIG_FIELDS
    if unknown:
        raise StateValidationError(f"unknown config fields: {', '.join(sorted(unknown))}")

    updated = copy.deepcopy(config)
    if "source_mode" in patch:
        value = patch["source_mode"]
        if value not in {"auto", "mock", "macos", "windows"}:
            raise StateValidationError("source_mode must be auto, mock, macos, or windows")
        updated["source_mode"] = value
    if "transition_ms" in patch:
        value = patch["transition_ms"]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 5000:
            raise StateValidationError("transition_ms must be between 0 and 5000")
        updated["transition_ms"] = int(value)
    if "non_music_hourly_max_percent" in patch:
        value = patch["non_music_hourly_max_percent"]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 20:
            raise StateValidationError("non_music_hourly_max_percent must be between 0 and 20")
        updated["non_music_hourly_max_percent"] = float(value)
    if "auto_insert_enabled" in patch:
        value = patch["auto_insert_enabled"]
        if not isinstance(value, bool):
            raise StateValidationError("auto_insert_enabled must be a boolean")
        updated["auto_insert_enabled"] = value
    for field in ("insert_min_interval_minutes",):
        if field not in patch:
            continue
        value = patch[field]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 120:
            raise StateValidationError(f"{field} must be between 0 and 120")
        updated[field] = float(value)
    if "visual_mode" in patch:
        value = patch["visual_mode"]
        if value not in VISUAL_MODES:
            raise StateValidationError("visual_mode must be album_cover, image, or video")
        updated["visual_mode"] = value
    if "visual_url" in patch:
        value = patch["visual_url"]
        if not isinstance(value, str):
            raise StateValidationError("visual_url must be a string")
        value = value.strip()
        if len(value) > 4096:
            raise StateValidationError("visual_url is too long")
        if value and not value.startswith(("/", "http://", "https://")):
            raise StateValidationError(
                "visual_url must be an http(s) URL or a local /media/ path"
            )
        updated["visual_url"] = value
    if "visual_aspect" in patch:
        value = patch["visual_aspect"]
        if value not in VISUAL_ASPECTS:
            raise StateValidationError(
                "visual_aspect must be 1:1, 3:4, 4:3, 2:3, 9:16, or 9:19.5"
            )
        updated["visual_aspect"] = value
    if "visual_size" in patch:
        value = patch["visual_size"]
        if value not in VISUAL_SIZES:
            raise StateValidationError("visual_size must be mini, tiny, small, medium, large, or fill")
        updated["visual_size"] = value
    if "visual_frame" in patch:
        value = patch["visual_frame"]
        if value not in VISUAL_FRAMES:
            raise StateValidationError("visual_frame must be none, light, or dark")
        updated["visual_frame"] = value
    if "visual_bg_conflict_threshold" in patch:
        value = patch["visual_bg_conflict_threshold"]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1:
            raise StateValidationError("visual_bg_conflict_threshold must be between 0 and 1")
        updated["visual_bg_conflict_threshold"] = float(value)
    if "right_bg_variant" in patch:
        value = patch["right_bg_variant"]
        if value not in RIGHT_BG_VARIANTS:
            raise StateValidationError("right_bg_variant must be dark or bright")
        updated["right_bg_variant"] = value
    if "bg_fill_mode" in patch:
        value = patch["bg_fill_mode"]
        if value not in BG_FILL_MODES:
            raise StateValidationError("bg_fill_mode must be analogous or contrast")
        updated["bg_fill_mode"] = value
    if "fullscreen_fit_threshold" in patch:
        value = patch["fullscreen_fit_threshold"]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1:
            raise StateValidationError("fullscreen_fit_threshold must be between 0 and 1")
        updated["fullscreen_fit_threshold"] = float(value)
    if "insert_min_song_seconds" in patch:
        value = patch["insert_min_song_seconds"]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 86400:
            raise StateValidationError("insert_min_song_seconds must be between 0 and 86400")
        updated["insert_min_song_seconds"] = float(value)
    if "insert_at_percent" in patch:
        value = patch["insert_at_percent"]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 100:
            raise StateValidationError("insert_at_percent must be between 0 and 100")
        updated["insert_at_percent"] = float(value)
    if "insert_hold_seconds" in patch:
        value = patch["insert_hold_seconds"]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 1 <= value <= 3600:
            raise StateValidationError("insert_hold_seconds must be between 1 and 3600")
        updated["insert_hold_seconds"] = float(value)
    if "midinsert_enabled" in patch:
        value = patch["midinsert_enabled"]
        if not isinstance(value, bool):
            raise StateValidationError("midinsert_enabled must be a boolean")
        updated["midinsert_enabled"] = value
    if "duration_min_seconds" in patch:
        value = patch["duration_min_seconds"]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 86400:
            raise StateValidationError("duration_min_seconds must be between 0 and 86400")
        updated["duration_min_seconds"] = float(value)
    if "duration_max_seconds" in patch:
        value = patch["duration_max_seconds"]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 86400:
            raise StateValidationError("duration_max_seconds must be between 0 and 86400")
        updated["duration_max_seconds"] = float(value)
    if updated["duration_max_seconds"] < updated["duration_min_seconds"]:
        raise StateValidationError(
            "duration_max_seconds must be greater than or equal to duration_min_seconds"
        )
    if "ambient_media_url" in patch:
        value = patch["ambient_media_url"]
        if not isinstance(value, str):
            raise StateValidationError("ambient_media_url must be a string")
        value = value.strip()
        if len(value) > 4096:
            raise StateValidationError("ambient_media_url is too long")
        if value and not value.startswith(("/", "http://", "https://")):
            raise StateValidationError(
                "ambient_media_url must be an http(s) URL or a local /media/ path"
            )
        updated["ambient_media_url"] = value
    if "ambient_media_type" in patch:
        value = patch["ambient_media_type"]
        if value not in AMBIENT_MEDIA_TYPES:
            raise StateValidationError("ambient_media_type must be image or video")
        updated["ambient_media_type"] = value
    return updated


def _updated_content(
    content: dict[str, dict[str, str]],
    section: str,
    patch: dict[str, Any],
) -> dict[str, dict[str, str]]:
    fields = CONTENT_FIELDS.get(section)
    if fields is None:
        raise StateValidationError("unknown content section")
    if not isinstance(patch, dict):
        raise StateValidationError("content update must be a JSON object")
    unknown = set(patch) - fields
    if unknown:
        raise StateValidationError(f"unknown content fields: {', '.join(sorted(unknown))}")

    updated = copy.deepcopy(content)
    section_content = updated[section]
    for field, value in patch.items():
        if not isinstance(value, str):
            raise StateValidationError(f"{field} must be a string")
        value = value.strip()
        if len(value) > 500:
            raise StateValidationError(f"{field} is too long")
        section_content[field] = value
    return updated


class StateStore:
    def __init__(
        self,
        config_path: Path | None = None,
        artist_event_matcher: Callable[[str], dict[str, Any] | None] | None = None,
        display_item_provider: Callable[[], list[dict[str, Any]]] | None = None,
        randomizer: random.Random | None = None,
    ) -> None:
        self._state = initial_state()
        self._config_path = config_path
        self._artist_event_matcher = artist_event_matcher
        self._display_item_provider = display_item_provider
        self._randomizer = randomizer or random.Random()
        self._lock = threading.RLock()
        self._subscribers: set[queue.Queue[dict[str, Any]]] = set()
        self._insert_timer: threading.Timer | None = None
        self._last_display_item_id: int | None = None
        self._last_auto_insert_monotonic: float | None = None
        self._last_auto_midinsert_by_id: dict[int, float] = {}
        self._hourly_inserts: deque[tuple[float, float]] = deque()
        self._midinsert_timer: threading.Timer | None = None
        self._midinsert_cursor: int = 0
        self._last_content_media_url = ""
        self._insert_generation = 0
        self._midinsert_generation = 0
        self._midinsert_triggered_identity: tuple[str, str, str] | None = None
        self._midinsert_last_skip_identity: tuple[str, str, str] | None = None
        self._observed_track_identity = self._track_identity(self._state["track"])
        self._observed_playing_seconds = 0.0
        self._observed_at = time.monotonic()
        if config_path and config_path.is_file():
            try:
                payload = json.loads(config_path.read_text(encoding="utf-8"))
                persisted_config = payload.get("config", payload)
                snowman_patch = payload.get("snowman", {})
                if isinstance(persisted_config, dict):
                    persisted_config = dict(persisted_config)
                    persisted_config.pop("christmas_fall_enabled", None)
                    persisted_config.pop("midinsert_cooldown_minutes", None)
                self._state["config"] = _updated_config(
                    self._state["config"],
                    persisted_config,
                )
                self._state["config"]["christmas_logo_enabled"] = payload.get("christmas_logo_enabled") is True
                try:
                    self._state["config"]["snowman"] = _updated_snowman_config(SNOWMAN_DEFAULTS, snowman_patch)
                except StateValidationError:
                    pass
                if isinstance(payload.get("content"), dict):
                    content = self._state["content"]
                    for section in CONTENT_FIELDS:
                        if section in payload["content"]:
                            content = _updated_content(
                                content,
                                section,
                                payload["content"][section],
                            )
                    self._state["content"] = content
            except (OSError, json.JSONDecodeError, StateValidationError):
                pass
        self._state["scheduler"] = {
            "midinsert_reason": "等待曲目更新",
            "fullscreen_reason": "等待符合条件的曲末",
            "last_midinsert": "", "last_fullscreen": "",
        }
        self._apply_artist_match_locked()

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            self._refresh_cooldowns_locked()
            return copy.deepcopy(self._state)

    def subscribe(self) -> queue.Queue[dict[str, Any]]:
        subscriber: queue.Queue[dict[str, Any]] = queue.Queue(maxsize=2)
        with self._lock:
            self._subscribers.add(subscriber)
        return subscriber

    def unsubscribe(self, subscriber: queue.Queue[dict[str, Any]]) -> None:
        with self._lock:
            self._subscribers.discard(subscriber)

    def update_track(self, patch: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(patch, dict):
            raise StateValidationError("track update must be a JSON object")

        unknown = set(patch) - (
            TRACK_STRING_FIELDS
            | {"playback_status", "is_playing", "position", "duration"}
        )
        if unknown:
            raise StateValidationError(f"unknown track fields: {', '.join(sorted(unknown))}")

        with self._lock:
            previous_track = copy.deepcopy(self._state["track"])
            track = copy.deepcopy(previous_track)
            observed_now = time.monotonic()
            previous_identity = self._track_identity(previous_track)
            if self._observed_track_identity != previous_identity:
                self._observed_track_identity = previous_identity
                self._observed_playing_seconds = 0.0
            elif previous_track.get("playback_status") == "playing":
                self._observed_playing_seconds += max(0.0, observed_now - self._observed_at)
            for field in TRACK_STRING_FIELDS:
                if field in patch:
                    value = patch[field]
                    if not isinstance(value, str):
                        raise StateValidationError(f"{field} must be a string")
                    track[field] = value.strip()

            if "playback_status" in patch:
                status = patch["playback_status"]
                if status not in PLAYBACK_STATUSES:
                    raise StateValidationError("playback_status must be playing, paused, or stopped")
                track["playback_status"] = status
                track["is_playing"] = status == "playing"

            if "is_playing" in patch:
                if not isinstance(patch["is_playing"], bool):
                    raise StateValidationError("is_playing must be a boolean")
                track["is_playing"] = patch["is_playing"]
                track["playback_status"] = "playing" if patch["is_playing"] else "paused"

            for field in ("position", "duration"):
                if field in patch:
                    value = patch[field]
                    if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))):
                        raise StateValidationError(f"{field} must be a non-negative number or null")
                    if value is not None and value < 0:
                        raise StateValidationError(f"{field} must be non-negative")
                    track[field] = None if value is None else float(value)

            if track.get("position") is not None and track.get("duration") is not None:
                track["position"] = min(track["position"], track["duration"])

            identity_changed = any(field in patch for field in ("title", "artist", "album"))
            if identity_changed and "id" not in patch:
                track["id"] = _track_id(track)

            natural_end = self._is_natural_end(
                previous_track,
                track,
                self._observed_playing_seconds,
            )
            self._state["track"] = track
            current_identity = self._track_identity(track)
            restarted = (
                current_identity == previous_identity
                and previous_track.get("playback_status") == "playing"
                and isinstance(previous_track.get("position"), (int, float))
                and isinstance(track.get("position"), (int, float))
                and previous_track.get("duration", 0)
                and previous_track["duration"] - previous_track["position"] <= 6
                and track["position"] + 6 < previous_track["position"]
            )
            if current_identity != previous_identity or restarted:
                self._midinsert_triggered_identity = None
                self._observed_playing_seconds = 0.0
            self._observed_track_identity = current_identity
            self._observed_at = observed_now
            if self._state["display"].get("control_mode") == "auto":
                if self._scheduled_insert_active_locked():
                    pass
                elif natural_end and self._try_start_auto_insert_locked():
                    pass
                else:
                    self._apply_artist_match_locked()
                self._drive_midinsert_locked()
            return self._commit_locked()

    def update_config(self, patch: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            config = _updated_config(self._state["config"], patch)
            self._state["config"] = config
            if not config["auto_insert_enabled"] and self._scheduled_insert_active_locked():
                self._cancel_insert_timer_locked()
                self._apply_artist_match_locked()
            if not config["midinsert_enabled"]:
                self._cancel_midinsert_timer_locked()
                self._clear_midinsert_display_locked()
            self._persist_settings_locked()
            return self._commit_locked()

    def update_snowman(self, patch: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            current = self._state["config"]
            snowman = _updated_snowman_config(current["snowman"], patch)
            config = {**current, "snowman": snowman}
            self._persist_settings_locked(config=config)
            self._state["config"] = config
            return self._commit_locked()

    def update_christmas_logo(self, patch: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(patch, dict) or set(patch) != {"enabled"} or not isinstance(patch["enabled"], bool):
            raise StateValidationError("Christmas logo requires one boolean field: enabled")
        with self._lock:
            config = {**self._state["config"], "christmas_logo_enabled": patch["enabled"]}
            self._persist_settings_locked(config=config)
            self._state["config"] = config
            return self._commit_locked()

    def update_display(self, patch: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(patch, dict):
            raise StateValidationError("display update must be a JSON object")
        unknown = set(patch) - {"mode", "control_mode"}
        if unknown:
            raise StateValidationError(f"unknown display fields: {', '.join(sorted(unknown))}")
        control_mode = patch.get("control_mode", "manual")
        if control_mode not in {"auto", "manual"}:
            raise StateValidationError("control_mode must be auto or manual")
        mode = patch.get("mode")
        if control_mode == "manual" and mode not in DISPLAY_MODES:
            raise StateValidationError(
                "mode must be now_playing, promotion, store_event, or ambient"
            )
        with self._lock:
            if (
                control_mode == "manual"
                and mode == "ambient"
                and not self._state["config"].get("ambient_media_url")
            ):
                raise StateValidationError("ambient_media_url is required before entering ambient mode")
            self._cancel_insert_timer_locked()
            self._cancel_midinsert_timer_locked()
            self._clear_midinsert_display_locked()
            display = copy.deepcopy(self._state["display"])
            display["control_mode"] = control_mode
            if control_mode == "auto":
                self._state["display"] = display
                self._apply_artist_match_locked()
                display = self._state["display"]
            else:
                display["mode"] = mode
                display["active_insert"] = None if mode == "now_playing" else mode
                display["artist_event_id"] = None
                display["display_item_id"] = None
                display["display_item_name"] = ""
                display["insert_source"] = (
                    "manual" if mode in {"promotion", "store_event", "ambient"} else None
                )
                display["insert_ends_at"] = None
                display["insert_duration_seconds"] = None
                display["matched_artist"] = ""
            display["transition"] = "crossfade"
            self._state["display"] = display
            return self._commit_locked()

    def preview_artist_event(self, event: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            self._cancel_insert_timer_locked()
            self._cancel_midinsert_timer_locked()
            self._clear_midinsert_display_locked()
            self._state["content"]["artist_notice"] = self._notice_from_event(event)
            display = copy.deepcopy(self._state["display"])
            display.update(
                {
                    "mode": "now_playing",
                    "control_mode": "manual",
                    "active_insert": None,
                    "artist_event_id": event.get("id"),
                    "display_item_id": None,
                    "display_item_name": "",
                    "insert_source": None,
                    "insert_ends_at": None,
                    "insert_duration_seconds": None,
                    "matched_artist": event.get("artist_name", ""),
                    "transition": "crossfade",
                }
            )
            self._state["display"] = display
            return self._commit_locked()

    def preview_display_item(self, item: dict[str, Any]) -> dict[str, Any]:
        if item.get("insert_placement") == "midinsert":
            raise StateValidationError("该素材仅用于左侧中段，请使用中段预览。")
        with self._lock:
            self._cancel_insert_timer_locked()
            self._cancel_midinsert_timer_locked()
            self._clear_midinsert_display_locked()
            mode = str(item.get("category") or "promotion")
            if mode not in {"promotion", "store_event"}:
                mode = "promotion"
            self._state["content"][mode] = self._fullscreen_content_from_item(item)
            display = copy.deepcopy(self._state["display"])
            display.update(
                {
                    "mode": mode,
                    "control_mode": "manual",
                    "active_insert": mode,
                    "artist_event_id": None,
                    "display_item_id": item.get("id"),
                    "display_item_name": str(item.get("name") or ""),
                    "insert_source": "manual",
                    "insert_ends_at": None,
                    "insert_duration_seconds": None,
                    "matched_artist": "",
                    "transition": "crossfade",
                }
            )
            self._state["display"] = display
            return self._commit_locked()

    def preview_midinsert(self, item: dict[str, Any]) -> dict[str, Any]:
        if not midinsert_eligible(item):
            raise StateValidationError(item.get("midinsert_note") or "中段预览需要已确认尺寸的非 16:9 图片或视频。")
        with self._lock:
            self._cancel_insert_timer_locked()
            self._cancel_midinsert_timer_locked()
            self._clear_midinsert_display_locked()
            self._apply_artist_match_locked()
            self._state["display"]["control_mode"] = "manual"
            pool_provider = self._display_item_provider
            try:
                self._display_item_provider = lambda: [item]
                self._try_start_midinsert_locked(self._track_identity(self._state["track"]))
            finally:
                self._display_item_provider = pool_provider
            return self._commit_locked()

    def content_changed(self, item_id: int, removed: bool = False) -> dict[str, Any]:
        with self._lock:
            display = self._state["display"]
            if removed and display.get("midinsert_media_id") == item_id:
                self._cancel_midinsert_timer_locked()
                self._clear_midinsert_display_locked()
            if removed and display.get("display_item_id") == item_id:
                self._cancel_insert_timer_locked()
                self._apply_artist_match_locked()
            # Editing an active item does not mutate its playback snapshot or deadline.
            return self._commit_locked()

    def finish_scheduled_insert(self, generation: int | None = None) -> dict[str, Any]:
        with self._lock:
            if generation is not None and generation != self._insert_generation:
                return copy.deepcopy(self._state)
            if not self._scheduled_insert_active_locked():
                return copy.deepcopy(self._state)
            self._cancel_insert_timer_locked()
            self._apply_artist_match_locked()
            self._state["display"]["transition"] = "crossfade"
            return self._commit_locked()

    def close(self) -> None:
        with self._lock:
            self._cancel_insert_timer_locked()
            self._cancel_midinsert_timer_locked()

    def refresh_artist_match(self) -> dict[str, Any]:
        with self._lock:
            if self._state["display"].get("control_mode") != "auto":
                return copy.deepcopy(self._state)
            if self._scheduled_insert_active_locked():
                return copy.deepcopy(self._state)
            before = copy.deepcopy(self._state["display"])
            self._apply_artist_match_locked()
            if self._state["display"] == before:
                return copy.deepcopy(self._state)
            return self._commit_locked()

    def update_content(self, section: str, patch: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            self._state["content"] = _updated_content(
                self._state["content"],
                section,
                patch,
            )
            self._persist_settings_locked()
            return self._commit_locked()

    def _persist_settings_locked(self, *, config: dict[str, Any] | None = None) -> None:
        if not self._config_path:
            return
        self._config_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self._config_path.with_suffix(self._config_path.suffix + ".tmp")
        settings = (self._state["config"] if config is None else config).copy()
        snowman = settings.pop("snowman")
        christmas_logo_enabled = settings.pop("christmas_logo_enabled")
        temporary.write_text(
            json.dumps(
                {
                    "config": settings,
                    "content": self._state["content"],
                    "snowman": snowman,
                    "christmas_logo_enabled": christmas_logo_enabled,
                },
                ensure_ascii=False,
                indent=2,
            ) + "\n",
            encoding="utf-8",
        )
        os.replace(temporary, self._config_path)

    @staticmethod
    def _fullscreen_content_from_item(item: dict[str, Any]) -> dict[str, str]:
        return {
            "kind": str(item.get("content_type") or "bean"),
            "eyebrow": str(item.get("eyebrow") or ""),
            "title": str(item.get("title") or ""),
            "details": str(item.get("details") or ""),
            "callout": str(item.get("callout") or ""),
            "footer": str(item.get("footer") or ""),
            "image_url": str(item.get("image_url") or ""),
            "media_url": str(item.get("media_url") or item.get("image_url") or ""),
            "media_type": str(item.get("media_type") or "image"),
        }

    @staticmethod
    def _track_identity(track: dict[str, Any]) -> tuple[str, str, str, str]:
        return tuple(
            str(track.get(field) or "").strip().casefold()
            for field in ("source_track_id", "title", "artist", "album")
        )

    @classmethod
    def _is_natural_end(
        cls,
        previous: dict[str, Any],
        current: dict[str, Any],
        observed_playing_seconds: float = 0,
    ) -> bool:
        if previous.get("playback_status") != "playing":
            return False
        position = previous.get("position")
        duration = previous.get("duration")
        if not isinstance(duration, (int, float)):
            return False
        if duration <= 0:
            return False
        near_reported_end = (
            isinstance(position, (int, float)) and duration - position <= 6
        )
        near_estimated_end = (
            position is None and observed_playing_seconds >= max(0, duration - 6)
        )
        if not near_reported_end and not near_estimated_end:
            return False

        changed_track = cls._track_identity(previous) != cls._track_identity(current)
        stopped = current.get("playback_status") == "stopped"
        restarted = (
            current.get("playback_status") == "playing"
            and isinstance(position, (int, float))
            and isinstance(current.get("position"), (int, float))
            and current["position"] + 6 < position
        )
        return changed_track or stopped or restarted

    def _scheduled_insert_active_locked(self) -> bool:
        display = self._state["display"]
        return (
            display.get("control_mode") == "auto"
            and display.get("mode") in {"promotion", "store_event"}
            and display.get("insert_source") == "scheduler"
        )

    def _try_start_auto_insert_locked(self) -> bool:
        config = self._state["config"]
        if not config.get("auto_insert_enabled") or not self._display_item_provider:
            self._state["scheduler"]["fullscreen_reason"] = "自动曲末关闭或内容源不可用"
            return False

        now = time.monotonic()
        minimum_interval = float(config.get("insert_min_interval_minutes", 20)) * 60
        if (
            self._last_auto_insert_monotonic is not None
            and now - self._last_auto_insert_monotonic < minimum_interval
        ):
            self._state["scheduler"]["fullscreen_reason"] = "曲末最小间隔未到"
            return False

        items = [item for item in self._display_item_provider() if item.get("insert_placement") != "midinsert"]
        if not items:
            self._state["scheduler"]["fullscreen_reason"] = "没有有效曲末素材"
            return False
        candidates = [
            item for item in items if int(item["id"]) != self._last_display_item_id
            and (not self._last_content_media_url or str(item.get("media_url") or item.get("image_url") or "") != self._last_content_media_url)
        ] or [item for item in items if int(item["id"]) != self._last_display_item_id] or items
        minimum_priority = min(int(item.get("priority") or 0) for item in candidates)
        weights = [
            1 + (int(item.get("priority") or 0) - minimum_priority) / 25
            for item in candidates
        ]
        item = self._randomizer.choices(candidates, weights=weights, k=1)[0]
        mode = str(item.get("category") or "promotion")
        if mode not in {"promotion", "store_event"}:
            mode = "promotion"
        duration = int(item.get("display_seconds") or 20)

        while self._hourly_inserts and now - self._hourly_inserts[0][0] >= 3600:
            self._hourly_inserts.popleft()
        used_seconds = sum(entry[1] for entry in self._hourly_inserts)
        hourly_budget = float(config.get("non_music_hourly_max_percent", 10)) * 36
        if hourly_budget <= 0 or used_seconds + duration > hourly_budget:
            self._state["scheduler"]["fullscreen_reason"] = "每小时预算不足"
            return False

        self._cancel_midinsert_timer_locked()
        self._clear_midinsert_display_locked()
        self._state["content"][mode] = self._fullscreen_content_from_item(item)
        self._state["display"].update(
            {
                "mode": mode,
                "control_mode": "auto",
                "active_insert": mode,
                "artist_event_id": None,
                "display_item_id": item.get("id"),
                "display_item_name": str(item.get("name") or ""),
                "insert_source": "scheduler",
                "insert_ends_at": (
                    datetime.now(timezone.utc) + timedelta(seconds=duration)
                ).isoformat(timespec="seconds"),
                "insert_duration_seconds": duration,
                "matched_artist": "",
                "transition": "crossfade",
            }
        )
        self._last_display_item_id = int(item["id"])
        self._last_content_media_url = str(item.get("media_url") or item.get("image_url") or "")
        self._last_auto_insert_monotonic = now
        self._hourly_inserts.append((now, duration))
        self._cancel_insert_timer_locked()
        generation = self._insert_generation
        timer = threading.Timer(duration, self.finish_scheduled_insert, args=(generation,))
        timer.daemon = True
        self._insert_timer = timer
        timer.start()
        self._state["scheduler"]["fullscreen_reason"] = "已触发自动全屏"
        self._state["scheduler"]["last_fullscreen"] = f"{_utc_now()} · {item.get('name', item['id'])}"
        return True

    def _cancel_insert_timer_locked(self) -> None:
        self._insert_generation += 1
        if self._insert_timer:
            self._insert_timer.cancel()
            self._insert_timer = None

    # ---- R9 左侧中段插播状态机（独立于 R8 场景插播，仅覆盖左侧视觉）----

    def _drive_midinsert_locked(self) -> None:
        """每次轨道更新时驱动中段插播状态机。仅覆盖左侧视觉，不改 display.mode。"""
        display = self._state["display"]
        config = self._state["config"]

        # 插播进行中：由 _midinsert_timer 负责切回；此处仅保证换曲时不重置计时（跨曲延续天然满足）。
        if display.get("midinsert_active"):
            self._state["scheduler"]["midinsert_reason"] = "中段展示中"
            return

        # 总开关关闭、或已被 R8 场景插播占据、或非 now_playing 常态时，不触发。
        if not config.get("midinsert_enabled"):
            self._state["scheduler"]["midinsert_reason"] = "中段开关关闭"
            return
        if self._scheduled_insert_active_locked():
            self._state["scheduler"]["midinsert_reason"] = "自动全屏展示中"
            return
        if display.get("mode") != "now_playing":
            self._state["scheduler"]["midinsert_reason"] = "当前不是歌曲画面"
            return

        track = self._state["track"]
        if track.get("playback_status") != "playing":
            self._state["scheduler"]["midinsert_reason"] = "播放器未在播放"
            return

        identity = self._track_identity(track)
        # 一曲一次：本曲已触发过则不再触发。
        if identity == self._midinsert_triggered_identity:
            self._state["scheduler"]["midinsert_reason"] = "本次歌曲播放已触发中段"
            return

        # 曲总时长门槛。
        duration = track.get("duration")
        min_song = float(config.get("insert_min_song_seconds", 240))
        if not isinstance(duration, (int, float)) or duration <= min_song:
            self._state["scheduler"]["midinsert_reason"] = "歌曲未超过最短曲长"
            return

        # 通用 position 可信度判定；不可信则跳过并打 [INSERT-SKIP]（按曲去重）。
        reliable, reason = evaluate_position_reliability(
            track.get("position"),
            track.get("duration"),
            float(config.get("duration_min_seconds", 30)),
            float(config.get("duration_max_seconds", 1800)),
        )
        if not reliable:
            self._state["scheduler"]["midinsert_reason"] = f"进度不可信：{reason}"
            if identity != self._midinsert_last_skip_identity:
                print(
                    format_skip_log(
                        reason or "unreliable",
                        track.get("position"),
                        track.get("duration"),
                        float(config.get("duration_min_seconds", 30)),
                        float(config.get("duration_max_seconds", 1800)),
                        str(track.get("title") or ""),
                    )
                )
                self._midinsert_last_skip_identity = identity
            return

        # 进度达标判定。
        percent = float(config.get("insert_at_percent", 50))
        progress = (float(track["position"]) / float(duration)) * 100
        if progress < percent:
            self._state["scheduler"]["midinsert_reason"] = "尚未达到中段进度"
            return

        self._try_start_midinsert_locked(identity, automatic=True)

    def _try_start_midinsert_locked(self, identity: tuple[str, str, str], automatic: bool = False) -> None:
        if not self._display_item_provider:
            return
        pool = sorted((item for item in self._display_item_provider() if midinsert_eligible(item)), key=lambda item: int(item["id"]))
        if not pool:
            # 空池 / 全失效：静默不插播，标记本曲已判定避免重复评估。
            self._state["scheduler"]["midinsert_reason"] = "没有符合投放位置、比例和有效期的中段素材"
            return

        now = time.monotonic()
        if automatic:
            pool = [
                item for item in pool
                if int(item["id"]) not in self._last_auto_midinsert_by_id
                or now - self._last_auto_midinsert_by_id[int(item["id"])]
                >= float(item.get("midinsert_cooldown_minutes", 30)) * 60
            ]
            if not pool:
                self._state["scheduler"]["midinsert_reason"] = "所有中段候选仍在冷却"
                return

        if self._midinsert_cursor >= len(pool):
            self._midinsert_cursor = 0
        media = pool[self._midinsert_cursor]
        self._midinsert_cursor = (self._midinsert_cursor + 1) % len(pool)

        if len(pool) > 1 and str(media.get("media_url") or "") == self._last_content_media_url:
            alternatives = [item for item in pool if item["media_url"] != self._last_content_media_url]
            if alternatives:
                media = alternatives[0]
                self._midinsert_cursor = (pool.index(media) + 1) % len(pool)
        if automatic:
            self._last_auto_midinsert_by_id[int(media["id"])] = now
            self._state["scheduler"]["midinsert_reason"] = "已触发自动中段"
            self._state["scheduler"]["last_midinsert"] = f"{_utc_now()} · {media.get('name', media['id'])}"
        hold_seconds = float(media.get("display_seconds") or 20)
        self._last_content_media_url = str(media["media_url"])

        self._state["display"].update(
            {
                "midinsert_active": True,
                "midinsert_media_id": media.get("id"),
                "midinsert_media_url": str(media.get("media_url") or ""),
                "midinsert_media_type": str(media.get("media_type") or "image"),
                "midinsert_aspect": str(media_aspect(media) or 1),
                "midinsert_size": media.get("midinsert_size") or self._state["config"].get("visual_size") or "medium",
                "midinsert_ends_at": (
                    datetime.now(timezone.utc) + timedelta(seconds=hold_seconds)
                ).isoformat(timespec="seconds"),
            }
        )
        if automatic:
            self._midinsert_triggered_identity = identity

        self._cancel_midinsert_timer_locked()
        generation = self._midinsert_generation
        timer = threading.Timer(hold_seconds, self.finish_midinsert, args=(generation,))
        timer.daemon = True
        self._midinsert_timer = timer
        timer.start()

    def finish_midinsert(self, generation: int | None = None) -> dict[str, Any]:
        """定时器回调：绝对停留时长走完，左侧回落到当时有效的常态视觉。"""
        with self._lock:
            if generation is not None and generation != self._midinsert_generation:
                return copy.deepcopy(self._state)
            self._cancel_midinsert_timer_locked()
            if not self._state["display"].get("midinsert_active"):
                return self._commit_locked()
            self._clear_midinsert_display_locked()
            return self._commit_locked()

    def _cancel_midinsert_timer_locked(self) -> None:
        self._midinsert_generation += 1
        if self._midinsert_timer:
            self._midinsert_timer.cancel()
            self._midinsert_timer = None

    def _clear_midinsert_display_locked(self) -> None:
        self._state["display"].update(
            {
                "midinsert_active": False,
                "midinsert_media_id": None,
                "midinsert_media_url": "",
                "midinsert_media_type": "image",
                "midinsert_aspect": "1:1",
                "midinsert_size": "medium",
                "midinsert_ends_at": None,
            }
        )


    @staticmethod
    def _notice_from_event(event: dict[str, Any]) -> dict[str, str]:
        return {
            "eyebrow": str(event.get("eyebrow") or "ARTIST IN TOWN"),
            "date_label": str(event.get("date_label") or "DATE TBA"),
            "time_label": str(event.get("time_label") or "TBA"),
            "venue": str(event.get("venue") or "VENUE TBA"),
            "city": str(event.get("city") or "CITY TBA"),
            "footer": str(event.get("footer") or "UPCOMING PERFORMANCE · VERIFIED LISTING"),
        }

    def _apply_artist_match_locked(self) -> None:
        display = copy.deepcopy(self._state["display"])
        display["control_mode"] = "auto"
        track = self._state["track"]
        event = None
        if (
            self._artist_event_matcher
            and track.get("playback_status") != "stopped"
            and track.get("artist")
        ):
            event = self._artist_event_matcher(str(track["artist"]))
        if event:
            self._state["content"]["artist_notice"] = self._notice_from_event(event)
            display.update(
                {
                    "mode": "now_playing",
                    "active_insert": None,
                    "artist_event_id": event.get("id"),
                    "display_item_id": None,
                    "display_item_name": "",
                    "insert_source": None,
                    "insert_ends_at": None,
                    "insert_duration_seconds": None,
                    "matched_artist": event.get("artist_name", ""),
                    "transition": "crossfade",
                }
            )
        else:
            display.update(
                {
                    "mode": "now_playing",
                    "active_insert": None,
                    "artist_event_id": None,
                    "display_item_id": None,
                    "display_item_name": "",
                    "insert_source": None,
                    "insert_ends_at": None,
                    "insert_duration_seconds": None,
                    "matched_artist": "",
                    "transition": "crossfade",
                }
            )
        self._state["display"] = display

    def prepare_live_source(self) -> dict[str, Any]:
        return self.update_track(
            {
                "title": "No active track",
                "artist": "CORD",
                "album": "Waiting for a media player",
                "cover_url": "",
                "app_name": "",
                "source_track_id": "",
                "playback_status": "stopped",
                "position": None,
                "duration": None,
                "position_accuracy": "unavailable",
            }
        )

    def update_system(
        self,
        *,
        source: str,
        connection: str,
        message: str = "",
    ) -> dict[str, Any]:
        with self._lock:
            system = copy.deepcopy(self._state["system"])
            next_values = {
                "source": source,
                "connection": connection,
                "message": message,
            }
            if all(system.get(key) == value for key, value in next_values.items()):
                return copy.deepcopy(self._state)
            system.update(next_values)
            self._state["system"] = system
            return self._commit_locked()

    def _refresh_cooldowns_locked(self) -> None:
        now = time.monotonic()
        items = self._display_item_provider() if self._display_item_provider else []
        self._state["scheduler"]["midinsert_cooldowns"] = [
            {
                "id": item["id"], "name": item.get("name", str(item["id"])),
                "remaining_seconds": max(0, round(
                    float(item.get("midinsert_cooldown_minutes", 30)) * 60
                    - (now - self._last_auto_midinsert_by_id[int(item["id"])])))
                    if int(item["id"]) in self._last_auto_midinsert_by_id else 0,
            }
            for item in items if midinsert_eligible(item)
        ]

    def _commit_locked(self) -> dict[str, Any]:
        self._refresh_cooldowns_locked()
        if self._state["display"]["control_mode"] != "auto":
            self._state["scheduler"]["midinsert_reason"] = "手动模式，自动中段暂停"
            self._state["scheduler"]["fullscreen_reason"] = "手动模式，自动曲末暂停"
        self._state["revision"] += 1
        self._state["updated_at"] = _utc_now()
        snapshot = copy.deepcopy(self._state)
        stale: list[queue.Queue[dict[str, Any]]] = []
        for subscriber in self._subscribers:
            try:
                if subscriber.full():
                    try:
                        subscriber.get_nowait()
                    except queue.Empty:
                        pass
                subscriber.put_nowait(snapshot)
            except queue.Full:
                stale.append(subscriber)
        for subscriber in stale:
            self._subscribers.discard(subscriber)
        return snapshot
