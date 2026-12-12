from __future__ import annotations

import json
import sqlite3
import struct
import tempfile
import unittest
from contextlib import closing
from datetime import datetime
from pathlib import Path

from app.display_items import DisplayItemStore, DisplayItemValidationError
from app.insert_media import InsertMediaStore
from app.media_metadata import midinsert_eligible, read_dimensions
from app.state_store import StateStore, StateValidationError


def poster(width=900, height=1600, **fields):
    return {"name": "Poster", "category": "store_event", "media_type": "image", "media_url": "https://example.com/poster.png", "media_width": width, "media_height": height, **fields}


def play(store, title, position, duration=300):
    return store.update_track({"title": title, "artist": "X", "album": "Y", "position": position, "duration": duration, "playback_status": "playing"})


class UnifiedContentTestCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.library = DisplayItemStore(self.root / "content.db", self.root)
        self.state = StateStore(display_item_provider=self.library.list_eligible)
        self.state.update_config({"midinsert_enabled": True, "insert_min_song_seconds": 60, "insert_min_interval_minutes": 0})

    def tearDown(self):
        self.state.close()
        self.temp.cleanup()

    def test_default_duration_is_twenty_and_shared(self):
        saved = self.library.create(poster())
        self.assertEqual(saved["display_seconds"], 20)
        d = play(self.state, "A", 160)["display"]
        self.assertEqual(d["midinsert_media_id"], saved["id"])
        delta = datetime.fromisoformat(d["midinsert_ends_at"]) - datetime.now().astimezone()
        self.assertGreater(delta.total_seconds(), 18)
        self.state.finish_midinsert()
        play(self.state, "A", 299)
        d = play(self.state, "B", 0)["display"]
        self.assertEqual(d["display_item_id"], saved["id"])
        self.assertEqual(d["insert_duration_seconds"], 20)

    def test_settings_from_christmas_fall_version_survive_rollback(self):
        config_path = self.root / "runtime.json"
        config_path.write_text(json.dumps({
            "config": {"christmas_fall_enabled": True, "visual_size": "tiny", "right_bg_variant": "bright"},
            "content": {"promotion": {"title": "Guest coffee"}},
        }), encoding="utf-8")
        with closing(StateStore(config_path=config_path)) as state:
            snapshot = state.snapshot()
            self.assertEqual(snapshot["config"]["visual_size"], "tiny")
            self.assertEqual(snapshot["config"]["right_bg_variant"], "bright")
            self.assertEqual(snapshot["content"]["promotion"]["title"], "Guest coffee")
            self.assertNotIn("christmas_fall_enabled", snapshot["config"])
            self.assertFalse(snapshot["config"]["christmas_logo_enabled"])
            state.update_config({"visual_size": "large"})
        persisted = json.loads(config_path.read_text(encoding="utf-8"))
        self.assertNotIn("christmas_fall_enabled", persisted["config"])
        self.assertEqual(persisted["config"]["right_bg_variant"], "bright")

    def test_snowman_settings_persist_without_interrupting_midinsert_preview(self):
        config_path = self.root / "snowman-runtime.json"
        item = self.library.create(poster())
        options = {"enabled": True, "position": "center", "size": "large", "interval": 45}
        with closing(StateStore(config_path=config_path)) as state:
            state.update_config({"visual_size": "tiny", "midinsert_enabled": False})
            preview = state.preview_midinsert(item)
            self.assertTrue(preview["display"]["midinsert_active"])
            changed = state.update_snowman(options)
            self.assertEqual(changed["display"], preview["display"])
            self.assertEqual(changed["config"], {**preview["config"], "snowman": options})

        persisted = json.loads(config_path.read_text(encoding="utf-8"))
        self.assertNotIn("snowman", persisted["config"])
        self.assertEqual(persisted["snowman"], options)
        with closing(StateStore(config_path=config_path)) as restored:
            self.assertEqual(restored.snapshot()["config"], changed["config"])

    def test_christmas_logo_persists_without_interrupting_midinsert_preview(self):
        config_path = self.root / "logo-runtime.json"
        item = self.library.create(poster())
        with closing(StateStore(config_path=config_path)) as state:
            state.update_snowman({"enabled": True})
            preview = state.preview_midinsert(item)
            self.assertFalse(preview["config"]["midinsert_enabled"])
            self.assertTrue(preview["display"]["midinsert_active"])
            changed = state.update_christmas_logo({"enabled": True})
            self.assertEqual(changed["display"], preview["display"])
            self.assertEqual(changed["config"], {**preview["config"], "christmas_logo_enabled": True})
            state.update_config({"right_bg_variant": "bright"})

        with closing(StateStore(config_path=config_path)) as restored:
            self.assertEqual(restored.snapshot()["config"], {**changed["config"], "right_bg_variant": "bright"})

    def test_horizontal_is_skipped_mid_but_fullscreen_still_works(self):
        saved = self.library.create(poster(1920, 1080))
        self.assertFalse(saved["midinsert_eligible"])
        self.assertFalse(play(self.state, "A", 160)["display"]["midinsert_active"])
        play(self.state, "A", 299)
        self.assertEqual(play(self.state, "B", 0)["display"]["display_item_id"], saved["id"])
        with self.assertRaises(StateValidationError):
            self.state.preview_midinsert(saved)

    def test_horizontal_filter_uses_actual_dimensions_with_tolerance(self):
        for dimensions in ((1920, 1080), (1280, 720), (1918, 1080)):
            self.assertFalse(midinsert_eligible(poster(*dimensions)))
        self.assertTrue(midinsert_eligible(poster(1200, 900)))
        self.assertFalse(midinsert_eligible(poster(0, 0)))

    def test_filter_moves_to_an_eligible_portrait(self):
        self.library.create(poster(1920, 1080, name="horizontal"))
        portrait = self.library.create(poster(name="portrait"))
        self.assertEqual(play(self.state, "A", 160)["display"]["midinsert_media_id"], portrait["id"])

    def test_single_position_applies_to_previews_and_automatic_inserts(self):
        fullscreen = self.library.create(poster(name="Fullscreen", insert_placement="fullscreen"))
        midinsert = self.library.create(poster(name="Left", insert_placement="midinsert"))
        with self.assertRaises(StateValidationError):
            self.state.preview_midinsert(fullscreen)
        with self.assertRaises(StateValidationError):
            self.state.preview_display_item(midinsert)
        self.assertEqual(play(self.state, "A", 160)["display"]["midinsert_media_id"], midinsert["id"])
        play(self.state, "A", 299)
        self.assertEqual(play(self.state, "B", 0)["display"]["display_item_id"], fullscreen["id"])
        self.state.finish_scheduled_insert()
        self.library.update(fullscreen["id"], {"enabled": False})
        play(self.state, "B", 299)
        self.assertEqual(play(self.state, "C", 0)["display"]["mode"], "now_playing")
        self.assertEqual(self.library.update(midinsert["id"], {"name": "Welcome"})["insert_placement"], "midinsert")
        with self.assertRaises(DisplayItemValidationError):
            self.library.update(midinsert["id"], {"insert_placement": "unsupported"})

    def test_local_header_overrides_bad_manual_dimensions(self):
        path = self.root / "horizontal.png"
        path.write_bytes(b"\x89PNG\r\n\x1a\n" + struct.pack(">I4sII", 13, b"IHDR", 1920, 1080))
        saved = self.library.create(poster(900, 1600, media_url="/media/horizontal.png"))
        self.assertEqual((saved["media_width"], saved["media_height"]), (1920, 1080))
        self.assertFalse(saved["midinsert_eligible"])

    def test_midinsert_size_applies_to_preview_and_next_playback(self):
        self.state.update_config({"visual_size": "small"})
        saved = self.library.create(poster(midinsert_size="fill"))
        self.assertEqual(self.state.preview_midinsert(saved)["display"]["midinsert_size"], "fill")
        updated = self.library.update(saved["id"], {"midinsert_size": "large"})
        self.assertEqual(self.state.content_changed(saved["id"])["display"]["midinsert_size"], "fill")
        self.state.update_display({"control_mode": "auto"})
        self.assertEqual(play(self.state, "A", 160)["display"]["midinsert_size"], updated["midinsert_size"])
        inherited = self.library.update(saved["id"], {"midinsert_size": ""})
        self.assertEqual(self.state.preview_midinsert(inherited)["display"]["midinsert_size"], "small")
        with self.assertRaises(DisplayItemValidationError):
            self.library.update(saved["id"], {"midinsert_size": "unsupported"})

    def test_existing_placement_library_backs_up_midinsert_size_upgrade(self):
        record = self.library.create(poster(insert_placement="midinsert"))
        path = self.library.database_path
        with closing(sqlite3.connect(path)) as connection, connection:
            connection.execute("ALTER TABLE display_items DROP COLUMN midinsert_size")
        upgraded = DisplayItemStore(path)
        self.assertEqual(upgraded.get(record["id"])["midinsert_size"], "")
        backup = path.with_name(path.name + ".pre-midinsert-size.bak")
        with closing(sqlite3.connect(backup)) as connection:
            columns = {row[1] for row in connection.execute("PRAGMA table_info(display_items)")}
            self.assertNotIn("midinsert_size", columns)
            self.assertEqual(connection.execute("SELECT insert_placement FROM display_items").fetchone()[0], "midinsert")
        upgraded.update(record["id"], {"midinsert_size": "fill"})
        self.assertEqual(DisplayItemStore(path).get(record["id"])["midinsert_size"], "fill")

    def test_video_is_supported_in_both_payloads(self):
        saved = self.library.create(poster(media_type="video", media_url="https://example.com/loop.mp4", display_seconds=12))
        self.assertEqual(saved["image_url"], "")
        d = play(self.state, "A", 160)["display"]
        self.assertEqual(d["midinsert_media_type"], "video")
        self.state.finish_midinsert()
        play(self.state, "A", 299)
        state = play(self.state, "B", 0)
        self.assertEqual(state["content"]["store_event"]["media_type"], "video")
        self.assertEqual(state["content"]["store_event"]["media_url"], saved["media_url"])
        self.assertEqual(state["display"]["insert_duration_seconds"], 12)

    def test_edit_does_not_mutate_active_mid_snapshot(self):
        saved = self.library.create(poster(display_seconds=12, midinsert_cooldown_minutes=0))
        before = play(self.state, "A", 160)["display"]
        self.library.update(saved["id"], {"media_url": "https://example.com/new.png", "media_width": 1200, "media_height": 900, "display_seconds": 30})
        self.state.content_changed(saved["id"])
        after = self.state.snapshot()["display"]
        self.assertEqual(after["midinsert_ends_at"], before["midinsert_ends_at"])
        self.assertEqual(after["midinsert_media_url"], before["midinsert_media_url"])
        self.state.finish_midinsert()
        d = play(self.state, "B", 160)["display"]
        self.assertEqual(d["midinsert_media_url"], "https://example.com/new.png")

    def test_edit_does_not_mutate_active_fullscreen_snapshot(self):
        saved = self.library.create(poster(display_seconds=12))
        self.state.update_config({"midinsert_enabled": False})
        play(self.state, "A", 299)
        before = play(self.state, "B", 0)
        self.library.update(saved["id"], {"display_seconds": 30, "title": "NEW"})
        self.state.content_changed(saved["id"])
        after = self.state.snapshot()
        self.assertEqual(after["display"]["insert_ends_at"], before["display"]["insert_ends_at"])
        self.assertNotEqual(after["content"]["store_event"]["title"], "NEW")
        self.state.finish_scheduled_insert()
        play(self.state, "B", 299)
        self.assertEqual(play(self.state, "C", 0)["display"]["insert_duration_seconds"], 30)

    def test_disable_stops_current_and_prevents_both(self):
        saved = self.library.create(poster())
        play(self.state, "A", 160)
        self.library.update(saved["id"], {"enabled": False})
        self.state.content_changed(saved["id"], removed=True)
        self.assertFalse(self.state.snapshot()["display"]["midinsert_active"])
        self.assertFalse(play(self.state, "B", 160)["display"]["midinsert_active"])
        play(self.state, "B", 299)
        self.assertEqual(play(self.state, "C", 0)["display"]["mode"], "now_playing")

    def test_fullscreen_clears_mid_and_stale_timers_cannot_end_new(self):
        self.library.create(poster())
        play(self.state, "A", 160)
        generation = self.state._midinsert_generation
        play(self.state, "A", 299)
        state = play(self.state, "B", 0)
        self.assertFalse(state["display"]["midinsert_active"])
        self.assertEqual(state["display"]["mode"], "store_event")
        self.state.finish_midinsert(generation)
        self.assertEqual(self.state.snapshot()["display"]["mode"], "store_event")
        generation = self.state._insert_generation
        self.state.finish_scheduled_insert()
        play(self.state, "B", 299)
        play(self.state, "C", 0)
        self.state.finish_scheduled_insert(generation)
        self.assertEqual(self.state.snapshot()["display"]["mode"], "store_event")

    def test_deleted_content_ends_active_fullscreen(self):
        saved = self.library.create(poster())
        self.state.preview_display_item(saved)
        self.library.delete(saved["id"])
        self.state.content_changed(saved["id"], removed=True)
        self.assertEqual(self.state.snapshot()["display"]["mode"], "now_playing")

    def test_duration_invalid_values_rejected(self):
        for value in (2, 3601, 1.5, True, float("nan")):
            with self.assertRaises(DisplayItemValidationError):
                self.library.create(poster(display_seconds=value))

    def test_media_change_resets_stale_dimensions(self):
        saved = self.library.create(poster())
        changed = self.library.update(saved["id"], {"media_url": "https://example.com/new.png"})
        self.assertEqual(changed["media_width"], 0)
        self.assertFalse(changed["midinsert_eligible"])

    def test_existing_config_reloads_after_video_was_shown(self):
        path = self.root / "runtime.json"
        first = StateStore(config_path=path)
        saved = self.library.create(poster(media_type="video", media_url="https://example.com/loop.mp4"))
        first.preview_display_item(saved)
        first.update_config({"visual_size": "tiny"})
        first.close()
        second = StateStore(config_path=path)
        self.assertEqual(second.snapshot()["config"]["visual_size"], "tiny")
        self.assertEqual(second.snapshot()["content"]["store_event"]["media_type"], "video")
        second.close()

    def test_legacy_insert_migration_is_idempotent_and_preserves_conflict(self):
        # The archived store still exists solely to produce the legacy schema for this test.
        legacy = InsertMediaStore(self.library.database_path)
        saved = self.library.create(poster(display_seconds=20))
        old = legacy.create({"name": "legacy", "media_url": saved["media_url"], "source_item_id": saved["id"], "hold_seconds": 5, "enabled": True})
        self.library.migrate_legacy_insert_media()
        rows = self.library.list()
        migrated = next(row for row in rows if row["legacy_insert_id"] == old["id"])
        self.assertEqual(migrated["display_seconds"], 5)
        self.assertTrue(migrated["migration_note"])
        self.library.migrate_legacy_insert_media()
        self.assertEqual(len(self.library.list()), 2)
        self.library.delete(migrated["id"])
        self.library.migrate_legacy_insert_media()
        self.assertEqual(len(self.library.list()), 1)
        import gc
        gc.collect()

    def test_identical_linked_legacy_record_is_not_duplicated(self):
        legacy = InsertMediaStore(self.library.database_path)
        saved = self.library.create(poster())
        legacy.create({"name": saved["name"], "media_url": saved["media_url"], "source_item_id": saved["id"], "hold_seconds": 20, "enabled": True})
        self.library.migrate_legacy_insert_media()
        self.assertEqual(len(self.library.list()), 1)
        import gc
        gc.collect()

    def test_mp4_header_dimensions(self):
        payload = bytearray(84)
        payload[76:84] = struct.pack(">II", 900 << 16, 1600 << 16)
        atom = struct.pack(">I4s", 92, b"tkhd") + payload
        path = self.root / "portrait.mp4"
        path.write_bytes(struct.pack(">I4s", len(atom) + 8, b"moov") + atom)
        self.assertEqual(read_dimensions(path), (900, 1600))

    def test_pre_migration_database_backup_keeps_old_schema(self):
        path = self.root / "old.db"
        with closing(sqlite3.connect(path)) as connection, connection:
            connection.execute("CREATE TABLE display_items (id INTEGER PRIMARY KEY, name TEXT, content_type TEXT, eyebrow TEXT DEFAULT '', title TEXT, details TEXT DEFAULT '', callout TEXT DEFAULT '', footer TEXT DEFAULT '', image_url TEXT DEFAULT '', active_from TEXT DEFAULT '', active_until TEXT DEFAULT '', enabled INTEGER DEFAULT 1, priority INTEGER DEFAULT 0, display_seconds INTEGER DEFAULT 10, created_at TEXT, updated_at TEXT)")
            connection.execute("INSERT INTO display_items (id,name,content_type,title,display_seconds) VALUES (7,'OLD','bean','TITLE',12)")
        upgraded = DisplayItemStore(path)
        self.assertEqual(upgraded.get(7)["display_seconds"], 12)
        self.assertEqual(upgraded.get(7)["insert_placement"], "both")
        backup = path.with_name(path.name + ".pre-unified-v1.bak")
        self.assertTrue(backup.exists())
        with closing(sqlite3.connect(backup)) as connection:
            columns = {row[1] for row in connection.execute("PRAGMA table_info(display_items)")}
            self.assertNotIn("media_url", columns)
            self.assertEqual(connection.execute("SELECT name FROM display_items WHERE id=7").fetchone()[0], "OLD")

    def test_existing_unified_library_is_backed_up_and_migrated_once(self):
        record = self.library.create(poster())
        path = self.library.database_path
        with closing(sqlite3.connect(path)) as connection, connection:
            connection.execute("ALTER TABLE display_items DROP COLUMN insert_placement")
        upgraded = DisplayItemStore(path)
        self.assertEqual(upgraded.get(record["id"])["insert_placement"], "both")
        backup = path.with_name(path.name + ".pre-insert-placement.bak")
        with closing(sqlite3.connect(backup)) as connection:
            columns = {row[1] for row in connection.execute("PRAGMA table_info(display_items)")}
            self.assertNotIn("insert_placement", columns)
            self.assertEqual(connection.execute("SELECT id FROM display_items").fetchone()[0], record["id"])
        upgraded.update(record["id"], {"insert_placement": "midinsert"})
        self.assertEqual(DisplayItemStore(path).get(record["id"])["insert_placement"], "midinsert")


if __name__ == "__main__":
    unittest.main()
