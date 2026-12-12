from __future__ import annotations

import sqlite3
from contextlib import contextmanager, closing
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from .media_metadata import VISUAL_SIZES, local_media_path, read_dimensions, media_aspect, midinsert_eligible


ITEM_FIELDS = {
    "name", "category", "content_type", "eyebrow", "title", "details", "callout", "footer",
    "media_url", "media_type", "media_width", "media_height", "image_url",
    "active_from", "active_until", "enabled", "priority", "display_seconds", "insert_placement",
    "midinsert_size", "midinsert_cooldown_minutes",
}
TEXT_FIELDS = ITEM_FIELDS - {"enabled", "priority", "display_seconds", "media_width", "media_height", "midinsert_cooldown_minutes"}
CONTENT_TYPES = {"bean", "event"}
CATEGORIES = {"promotion", "store_event"}
INSERT_PLACEMENTS = {"both", "fullscreen", "midinsert"}
DATABASE_FIELDS = (
    "name", "category", "content_type", "eyebrow", "title", "details", "callout", "footer",
    "image_url", "media_url", "media_type", "media_width", "media_height",
    "active_from", "active_until", "enabled", "priority", "display_seconds", "insert_placement",
    "midinsert_size", "midinsert_cooldown_minutes",
)


class DisplayItemValidationError(ValueError):
    pass


def _date_value(value: Any, field: str) -> str:
    if not isinstance(value, str):
        raise DisplayItemValidationError(f"{field} must be a string")
    value = value.strip()
    if value:
        try:
            date.fromisoformat(value)
        except ValueError as exc:
            raise DisplayItemValidationError(f"{field} must use YYYY-MM-DD") from exc
    return value


def _validated_item(payload: dict[str, Any], existing: dict[str, Any] | None = None) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise DisplayItemValidationError("display item must be a JSON object")
    unknown = set(payload) - ITEM_FIELDS
    if unknown:
        raise DisplayItemValidationError(f"unknown display item fields: {', '.join(sorted(unknown))}")
    item = {
        "name": "", "category": "promotion", "content_type": "bean",
        "eyebrow": "NEW BEAN · CURRENT ROTATION", "title": "", "details": "", "callout": "",
        "footer": "ASK THE BARISTA · WHILE AVAILABLE", "image_url": "", "media_url": "",
        "media_type": "image", "media_width": 0, "media_height": 0,
        "active_from": "", "active_until": "", "enabled": True, "priority": 0, "display_seconds": 20,
        "insert_placement": "both", "midinsert_size": "", "midinsert_cooldown_minutes": 30,
    }
    if existing:
        item.update({key: existing[key] for key in ITEM_FIELDS if key in existing})
    for field in TEXT_FIELDS:
        if field not in payload:
            continue
        value = payload[field]
        if not isinstance(value, str):
            raise DisplayItemValidationError(f"{field} must be a string")
        value = value.strip()
        if len(value) > (4096 if field in {"media_url", "image_url"} else 1000):
            raise DisplayItemValidationError(f"{field} is too long")
        item[field] = value
    if "image_url" in payload and "media_url" not in payload:
        item["media_url"] = item["image_url"]
        item["media_type"] = "image"
    if "category" not in payload and existing is None:
        item["category"] = "store_event" if item["content_type"] == "event" else "promotion"
    elif "category" in payload and "content_type" not in payload:
        item["content_type"] = "event" if item["category"] == "store_event" else "bean"
    if item["content_type"] not in CONTENT_TYPES or item["category"] not in CATEGORIES:
        raise DisplayItemValidationError("invalid content type or category")
    if item["insert_placement"] not in INSERT_PLACEMENTS:
        raise DisplayItemValidationError("投放位置必须是曲末与中段、仅曲末全屏或仅左侧中段。")
    if item["midinsert_size"] and item["midinsert_size"] not in VISUAL_SIZES:
        raise DisplayItemValidationError("中段海报尺寸必须沿用全局设置或选择有效档位。")
    if item["media_type"] not in {"image", "video"}:
        raise DisplayItemValidationError("media_type must be image or video")
    if item["media_url"] and not item["media_url"].startswith(("/media/", "http://", "https://")):
        raise DisplayItemValidationError("media_url must be an http(s) URL or a local /media/ path")
    if existing and (item["media_url"], item["media_type"]) != (existing["media_url"], existing["media_type"]):
        item["media_width"] = item["media_height"] = 0
    for field in ("media_width", "media_height"):
        if field in payload:
            value = payload[field]
            if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 100000:
                raise DisplayItemValidationError(f"{field} must be an integer between 0 and 100000")
            item[field] = value
    if bool(item["media_width"]) != bool(item["media_height"]):
        raise DisplayItemValidationError("media_width and media_height must both be set or both be zero")
    item["image_url"] = item["media_url"] if item["media_type"] == "image" else ""
    if "enabled" in payload:
        if not isinstance(payload["enabled"], bool):
            raise DisplayItemValidationError("enabled must be a boolean")
        item["enabled"] = payload["enabled"]
    for field, minimum, maximum in (("priority", -100, 100), ("display_seconds", 3, 3600), ("midinsert_cooldown_minutes", 0, 120)):
        if field in payload:
            value = payload[field]
            if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
                raise DisplayItemValidationError(f"{field} must be an integer between {minimum} and {maximum}")
            item[field] = value
    item["active_from"] = _date_value(item["active_from"], "active_from")
    item["active_until"] = _date_value(item["active_until"], "active_until")
    if item["active_from"] and item["active_until"] and item["active_from"] > item["active_until"]:
        raise DisplayItemValidationError("active_from cannot be later than active_until")
    if not item["name"]:
        raise DisplayItemValidationError("name is required")
    if not item["title"] and not item["media_url"]:
        raise DisplayItemValidationError("title or media_url is required")
    return item


class DisplayItemStore:
    def __init__(self, database_path: Path, media_root: Path | None = None) -> None:
        self.database_path = database_path
        self.media_root = media_root
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    @contextmanager
    def _connect(self):
        connection = sqlite3.connect(self.database_path, timeout=5)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 5000")
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            old_columns = {row["name"] for row in connection.execute("PRAGMA table_info(display_items)")}
            if old_columns and not {"insert_placement", "midinsert_size", "midinsert_cooldown_minutes"} <= old_columns:
                if "media_url" not in old_columns:
                    suffix = ".pre-unified-v1.bak"
                elif "insert_placement" not in old_columns:
                    suffix = ".pre-insert-placement.bak"
                elif "midinsert_size" not in old_columns:
                    suffix = ".pre-midinsert-size.bak"
                else:
                    suffix = ".pre-item-cooldown.bak"
                backup = self.database_path.with_name(self.database_path.name + suffix)
                if not backup.exists():
                    temporary = backup.with_suffix(".bak.tmp")
                    # A separate reader can copy the original snapshot while the write lock
                    # keeps another process from changing it before the migration.
                    with closing(sqlite3.connect(self.database_path)) as source, closing(sqlite3.connect(temporary)) as target:
                        source.backup(target)
                    temporary.replace(backup)
            connection.execute(
                """CREATE TABLE IF NOT EXISTS display_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'promotion', content_type TEXT NOT NULL,
                    eyebrow TEXT NOT NULL DEFAULT '', title TEXT NOT NULL,
                    details TEXT NOT NULL DEFAULT '', callout TEXT NOT NULL DEFAULT '',
                    footer TEXT NOT NULL DEFAULT '', image_url TEXT NOT NULL DEFAULT '',
                    active_from TEXT NOT NULL DEFAULT '', active_until TEXT NOT NULL DEFAULT '',
                    enabled INTEGER NOT NULL DEFAULT 1, priority INTEGER NOT NULL DEFAULT 0,
                    display_seconds INTEGER NOT NULL DEFAULT 20, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                )"""
            )
            columns = {row["name"] for row in connection.execute("PRAGMA table_info(display_items)")}
            additions = {
                "image_url": "TEXT NOT NULL DEFAULT ''", "category": "TEXT NOT NULL DEFAULT 'promotion'",
                "media_url": "TEXT NOT NULL DEFAULT ''", "media_type": "TEXT NOT NULL DEFAULT 'image'",
                "media_width": "INTEGER NOT NULL DEFAULT 0", "media_height": "INTEGER NOT NULL DEFAULT 0",
                "legacy_insert_id": "INTEGER", "migration_note": "TEXT NOT NULL DEFAULT ''",
                "insert_placement": "TEXT NOT NULL DEFAULT 'both'",
                "midinsert_size": "TEXT NOT NULL DEFAULT ''",
                "midinsert_cooldown_minutes": "INTEGER NOT NULL DEFAULT 30",
            }
            for name, declaration in additions.items():
                if name not in columns:
                    connection.execute(f"ALTER TABLE display_items ADD COLUMN {name} {declaration}")
            if "category" not in columns:
                connection.execute("UPDATE display_items SET category='store_event' WHERE content_type='event'")
            if "media_url" not in columns:
                connection.execute("UPDATE display_items SET media_url=image_url")
            connection.execute("CREATE UNIQUE INDEX IF NOT EXISTS display_items_legacy_insert_idx ON display_items(legacy_insert_id)")
            connection.execute("CREATE INDEX IF NOT EXISTS display_items_category_active_idx ON display_items(category, enabled, active_from, active_until, priority)")
            connection.execute("CREATE TABLE IF NOT EXISTS app_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
            rows = connection.execute("SELECT id, media_url FROM display_items WHERE media_url<>'' AND media_width=0").fetchall()
            for row in rows:
                path = local_media_path(row["media_url"], self.media_root)
                dimensions = read_dimensions(path) if path else None
                if dimensions and all(value > 0 for value in dimensions):
                    connection.execute("UPDATE display_items SET media_width=?, media_height=? WHERE id=?", (*dimensions, row["id"]))

    def _metadata(self, item: dict[str, Any]) -> dict[str, Any]:
        path = local_media_path(item["media_url"], self.media_root)
        if path and path.is_file():
            dimensions = read_dimensions(path)
            # Local headers are authoritative; an unreadable file is fullscreen-only.
            item["media_width"], item["media_height"] = dimensions or (0, 0)
        return item

    def list(self) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute("SELECT * FROM display_items ORDER BY enabled DESC, priority DESC, id ASC").fetchall()
        return [self._public(row) for row in rows]

    def list_eligible(self, today: date | None = None) -> list[dict[str, Any]]:
        today_value = (today or date.today()).isoformat()
        return [item for item in self.list() if item["enabled"]
                and (not item["active_from"] or today_value >= item["active_from"])
                and (not item["active_until"] or today_value <= item["active_until"])]

    def get(self, item_id: int) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM display_items WHERE id=?", (item_id,)).fetchone()
        return self._public(row) if row else None

    @staticmethod
    def _insert(connection, item: dict[str, Any], now: str) -> int:
        names = ", ".join(DATABASE_FIELDS)
        placeholders = ", ".join("?" for _ in DATABASE_FIELDS)
        cursor = connection.execute(
            f"INSERT INTO display_items ({names}, created_at, updated_at) VALUES ({placeholders}, ?, ?)",
            (*[item[key] for key in DATABASE_FIELDS], now, now),
        )
        return int(cursor.lastrowid)

    def create(self, payload: dict[str, Any]) -> dict[str, Any]:
        item = self._metadata(_validated_item(payload))
        now = datetime.now(timezone.utc).isoformat(timespec="microseconds")
        with self._connect() as connection:
            item_id = self._insert(connection, item, now)
        return self.get(item_id) or {}

    def update(self, item_id: int, payload: dict[str, Any]) -> dict[str, Any] | None:
        existing = self.get(item_id)
        if not existing:
            return None
        item = self._metadata(_validated_item(payload, existing))
        now = datetime.now(timezone.utc).isoformat(timespec="microseconds")
        assignments = ", ".join(f"{key}=?" for key in DATABASE_FIELDS)
        with self._connect() as connection:
            connection.execute(f"UPDATE display_items SET {assignments}, updated_at=?, migration_note='' WHERE id=?",
                               (*[item[key] for key in DATABASE_FIELDS], now, item_id))
        return self.get(item_id)

    def delete(self, item_id: int) -> bool:
        with self._connect() as connection:
            return connection.execute("DELETE FROM display_items WHERE id=?", (item_id,)).rowcount > 0

    def migrate_legacy_promotion(self, content: dict[str, Any]) -> dict[str, Any] | None:
        migration_key = "legacy_promotion_migrated_v1"
        with self._connect() as connection:
            if connection.execute("SELECT 1 FROM app_meta WHERE key=?", (migration_key,)).fetchone():
                return None
            has_items = connection.execute("SELECT 1 FROM display_items LIMIT 1").fetchone()
            created_id = None
            title = str(content.get("title") or "").strip()
            if not has_items and title:
                payload = {key: str(content.get(key) or "") for key in ("eyebrow", "title", "details", "callout", "footer", "image_url")}
                payload.update(name=" ".join(title.split())[:120], content_type=content.get("kind") if content.get("kind") in CONTENT_TYPES else "bean")
                item = self._metadata(_validated_item(payload))
                created_id = self._insert(connection, item, datetime.now(timezone.utc).isoformat())
            connection.execute("INSERT INTO app_meta(key,value) VALUES (?,?)", (migration_key, datetime.now(timezone.utc).isoformat()))
        return self.get(created_id) if created_id else None

    def migrate_legacy_insert_media(self, default_seconds: float = 20) -> None:
        """Transactional and idempotent. Conflicts remain distinct and visibly marked."""
        key = "unified_insert_media_migrated_v1"
        now = datetime.now(timezone.utc).isoformat(timespec="microseconds")
        with self._connect() as connection:
            if connection.execute("SELECT 1 FROM app_meta WHERE key=?", (key,)).fetchone():
                return
            exists = connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='insert_media'").fetchone()
            if exists:
                sources = connection.execute("SELECT * FROM insert_media ORDER BY id").fetchall()
                existing = connection.execute("SELECT * FROM display_items WHERE legacy_insert_id IS NULL").fetchall()
                by_id = {row["id"]: row for row in existing}
                for source in sources:
                    source = dict(source)
                    seconds = max(3, min(3600, int(source["hold_seconds"] or default_seconds)))
                    linked = by_id.get(source.get("source_item_id"))
                    equivalent = linked and linked["media_url"] == source["media_url"] and linked["media_type"] == source["media_type"] and linked["display_seconds"] == seconds and bool(linked["enabled"]) == bool(source["enabled"]) and linked["active_from"] == source["active_from"] and linked["active_until"] == source["active_until"]
                    if equivalent:
                        continue
                    candidates = [row for row in existing if row["name"] == source["name"] and row["media_url"] == source["media_url"]]
                    category = linked["category"] if linked else candidates[0]["category"] if len(candidates) == 1 else "promotion"
                    item = self._metadata(_validated_item({
                        "name": source["name"] or "迁入素材", "category": category,
                        "media_url": source["media_url"], "media_type": source["media_type"],
                        "display_seconds": seconds, "enabled": bool(source["enabled"]),
                        "active_from": source["active_from"], "active_until": source["active_until"],
                    }))
                    item_id = self._insert(connection, item, now)
                    note = "由旧中段库迁入；保留原时长与启用状态，请核对分类及重复内容。"
                    if linked:
                        note = "与来源记录存在配置差异，已保留为独立内容；请核对后合并。"
                    connection.execute("UPDATE display_items SET legacy_insert_id=?, migration_note=? WHERE id=?", (source["id"], note, item_id))
            connection.execute("INSERT INTO app_meta(key,value) VALUES (?,?)", (key, now))

    @staticmethod
    def _public(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        item["enabled"] = bool(item["enabled"])
        item["media_aspect"] = media_aspect(item)
        item["midinsert_eligible"] = midinsert_eligible(item)
        if item["insert_placement"] == "fullscreen":
            item["midinsert_note"] = "仅曲末全屏"
        elif item["insert_placement"] == "midinsert":
            item["midinsert_note"] = "仅左侧中段"
            if not item["midinsert_eligible"]:
                item["midinsert_note"] += " · 待换用尺寸已确认的非 16:9 图片或视频"
        elif not item["media_url"]:
            item["midinsert_note"] = "纯文字内容仅用于曲末全屏展示"
        elif item["media_aspect"] is None:
            item["midinsert_note"] = "尺寸未确认，中段跳过；编辑保存以识别尺寸"
        elif not item["midinsert_eligible"]:
            item["midinsert_note"] = "16:9 横版素材：中段跳过，仅曲末展示"
        else:
            item["midinsert_note"] = "中段与曲末共用"
        return item
