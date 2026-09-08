from __future__ import annotations

import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

# 与 state_store 左侧视觉白名单保持一致（此处内联常量，避免跨模块耦合导入）
INSERT_ASPECTS = {"1:1", "3:4", "4:3", "2:3", "9:16", "9:19.5"}
INSERT_SIZES = {"mini", "tiny", "small", "medium", "large", "fill"}
INSERT_MEDIA_TYPES = {"image", "video"}

ITEM_FIELDS = {
    "name",
    "media_type",
    "media_url",
    "aspect",
    "size",
    "hold_seconds",
    "enabled",
    "active_from",
    "active_until",
    "source_item_id",
}

class InsertMediaValidationError(ValueError):
    pass

def _date_value(value: Any, field: str) -> str:
    if not isinstance(value, str):
        raise InsertMediaValidationError(f"{field} must be a string")
    value = value.strip()
    if not value:
        return ""
    try:
        date.fromisoformat(value)
    except ValueError as exc:
        raise InsertMediaValidationError(f"{field} must use YYYY-MM-DD") from exc
    return value

def _validated_item(payload: dict[str, Any], existing: dict[str, Any] | None = None) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise InsertMediaValidationError("insert media must be a JSON object")
    unknown = set(payload) - ITEM_FIELDS
    if unknown:
        raise InsertMediaValidationError(
            f"unknown insert media fields: {', '.join(sorted(unknown))}"
        )

    item: dict[str, Any] = {
        "name": "",
        "media_type": "image",
        "media_url": "",
        "aspect": "1:1",
        "size": "medium",
        "hold_seconds": None,
        "enabled": False,
        "active_from": "",
        "active_until": "",
        "source_item_id": None,
    }
    if existing:
        item.update({key: existing[key] for key in ITEM_FIELDS if key in existing})

    for field in ("name", "media_type", "media_url", "aspect", "size", "active_from", "active_until"):
        if field not in payload:
            continue
        value = payload[field]
        if not isinstance(value, str):
            raise InsertMediaValidationError(f"{field} must be a string")
        value = value.strip()
        max_length = 4096 if field == "media_url" else 1000
        if len(value) > max_length:
            raise InsertMediaValidationError(f"{field} is too long")
        item[field] = value

    if item["media_type"] not in INSERT_MEDIA_TYPES:
        raise InsertMediaValidationError("media_type must be image or video")
    if item["aspect"] not in INSERT_ASPECTS:
        raise InsertMediaValidationError(
            "aspect must be 1:1, 3:4, 4:3, 2:3, 9:16, or 9:19.5"
        )
    if item["size"] not in INSERT_SIZES:
        raise InsertMediaValidationError(
            "size must be mini, tiny, small, medium, large, or fill"
        )
    if not item["media_url"]:
        raise InsertMediaValidationError("media_url is required")
    if not item["media_url"].startswith(("/media/", "http://", "https://")):
        raise InsertMediaValidationError(
            "media_url must be an http(s) URL or a local /media/ path"
        )

    if "hold_seconds" in payload:
        value = payload["hold_seconds"]
        if value is None or value == "":
            item["hold_seconds"] = None
        elif isinstance(value, bool) or not isinstance(value, (int, float)):
            raise InsertMediaValidationError("hold_seconds must be a number or null")
        elif not 1 <= value <= 3600:
            raise InsertMediaValidationError("hold_seconds must be between 1 and 3600")
        else:
            item["hold_seconds"] = int(value)

    if "enabled" in payload:
        if not isinstance(payload["enabled"], bool):
            raise InsertMediaValidationError("enabled must be a boolean")
        item["enabled"] = payload["enabled"]

    if "source_item_id" in payload:
        value = payload["source_item_id"]
        if value is None or value == "":
            item["source_item_id"] = None
        elif isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise InsertMediaValidationError("source_item_id must be a positive integer or null")
        else:
            item["source_item_id"] = value

    item["active_from"] = _date_value(item["active_from"], "active_from")
    item["active_until"] = _date_value(item["active_until"], "active_until")
    if item["active_from"] and item["active_until"] and item["active_from"] > item["active_until"]:
        raise InsertMediaValidationError("active_from cannot be later than active_until")
    if not item["name"]:
        # name 缺省时用 url 结尾作占位，便于列表识别
        tail = item["media_url"].rstrip("/").split("/")[-1]
        item["name"] = (tail or "insert-media")[:120]
    return item

class InsertMediaStore:
    """左侧中段插播素材库，独立于全屏内容库 display_items。"""

    def __init__(self, database_path: Path) -> None:
        self.database_path = database_path
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=5)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 5000")
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS insert_media (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL DEFAULT '',
                    media_type TEXT NOT NULL DEFAULT 'image',
                    media_url TEXT NOT NULL,
                    aspect TEXT NOT NULL DEFAULT '1:1',
                    size TEXT NOT NULL DEFAULT 'medium',
                    hold_seconds INTEGER,
                    enabled INTEGER NOT NULL DEFAULT 0,
                    active_from TEXT NOT NULL DEFAULT '',
                    active_until TEXT NOT NULL DEFAULT '',
                    source_item_id INTEGER,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS insert_media_active_idx "
                "ON insert_media(enabled, active_from, active_until, id)"
            )

    def list(self) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM insert_media ORDER BY enabled DESC, id ASC"
            ).fetchall()
        return [self._public(row) for row in rows]

    def list_eligible(self, today: date | None = None) -> list[dict[str, Any]]:
        today_value = (today or date.today()).isoformat()
        return [
            item
            for item in self.list()
            if item["enabled"]
            and (not item["active_from"] or today_value >= item["active_from"])
            and (not item["active_until"] or today_value <= item["active_until"])
        ]

    def get(self, item_id: int) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM insert_media WHERE id = ?", (item_id,)
            ).fetchone()
        return self._public(row) if row else None

    def create(self, payload: dict[str, Any]) -> dict[str, Any]:
        item = _validated_item(payload)
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self._connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO insert_media (
                    name, media_type, media_url, aspect, size, hold_seconds,
                    enabled, active_from, active_until, source_item_id,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (*self._database_values(item), now, now),
            )
            item_id = int(cursor.lastrowid)
        return self.get(item_id) or {}

    def update(self, item_id: int, payload: dict[str, Any]) -> dict[str, Any] | None:
        existing = self.get(item_id)
        if not existing:
            return None
        item = _validated_item(payload, existing)
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self._connect() as connection:
            connection.execute(
                """
                UPDATE insert_media SET
                    name = ?, media_type = ?, media_url = ?, aspect = ?, size = ?,
                    hold_seconds = ?, enabled = ?, active_from = ?, active_until = ?,
                    source_item_id = ?, updated_at = ?
                WHERE id = ?
                """,
                (*self._database_values(item), now, item_id),
            )
        return self.get(item_id)

    def delete(self, item_id: int) -> bool:
        with self._connect() as connection:
            cursor = connection.execute("DELETE FROM insert_media WHERE id = ?", (item_id,))
            return cursor.rowcount > 0

    def mirror_from_display_item(self, item: dict[str, Any]) -> dict[str, Any] | None:
        """半自动镜像：全屏内容库新增带图内容时，自动灌入一条禁用的插播素材。

        只搬 image_url + 有效期，纯文字（无 image_url）返回 None 跳过。
        同一 source_item_id 已存在镜像则不重复创建。
        """
        image_url = str(item.get("image_url") or "").strip()
        source_id = item.get("id")
        if not image_url or not isinstance(source_id, int):
            return None
        with self._connect() as connection:
            existing = connection.execute(
                "SELECT id FROM insert_media WHERE source_item_id = ?", (source_id,)
            ).fetchone()
        if existing:
            return None
        name = str(item.get("name") or "").strip() or None
        return self.create(
            {
                "name": name or "",
                "media_type": "image",
                "media_url": image_url,
                "active_from": str(item.get("active_from") or ""),
                "active_until": str(item.get("active_until") or ""),
                "enabled": False,
                "source_item_id": source_id,
            }
        )

    @staticmethod
    def _database_values(item: dict[str, Any]) -> tuple[Any, ...]:
        return (
            item["name"],
            item["media_type"],
            item["media_url"],
            item["aspect"],
            item["size"],
            item["hold_seconds"],
            1 if item["enabled"] else 0,
            item["active_from"],
            item["active_until"],
            item["source_item_id"],
        )

    @staticmethod
    def _public(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": int(row["id"]),
            "name": row["name"],
            "media_type": row["media_type"],
            "media_url": row["media_url"],
            "aspect": row["aspect"],
            "size": row["size"],
            "hold_seconds": (int(row["hold_seconds"]) if row["hold_seconds"] is not None else None),
            "enabled": bool(row["enabled"]),
            "active_from": row["active_from"],
            "active_until": row["active_until"],
            "source_item_id": (int(row["source_item_id"]) if row["source_item_id"] is not None else None),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }
