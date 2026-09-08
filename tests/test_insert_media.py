from __future__ import annotations

import gc
import tempfile
import unittest
from pathlib import Path

from app.insert_media import InsertMediaStore, InsertMediaValidationError

class InsertMediaStoreTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.store = InsertMediaStore(Path(self.temporary.name) / "cord-screen.db")

    def tearDown(self) -> None:
        self.store = None
        gc.collect()
        try:
            self.temporary.cleanup()
        except (PermissionError, OSError):
            pass

    def test_create_defaults_disabled(self) -> None:
        item = self.store.create({"media_url": "/media/a.png"})
        self.assertFalse(item["enabled"])
        self.assertEqual(item["media_type"], "image")
        self.assertEqual(item["aspect"], "1:1")
        self.assertEqual(item["size"], "medium")
        self.assertIsNone(item["hold_seconds"])

    def test_validation_rejects_bad_values(self) -> None:
        with self.assertRaises(InsertMediaValidationError):
            self.store.create({"media_url": "ftp://x"})
        with self.assertRaises(InsertMediaValidationError):
            self.store.create({"media_url": "/media/a.png", "aspect": "5:4"})
        with self.assertRaises(InsertMediaValidationError):
            self.store.create({"media_url": "/media/a.png", "size": "huge"})
        with self.assertRaises(InsertMediaValidationError):
            self.store.create({"media_url": "/media/a.png", "hold_seconds": 99999})

    def test_list_eligible_only_enabled_and_in_range(self) -> None:
        self.store.create({"media_url": "/media/off.png", "enabled": False})
        self.store.create({"media_url": "/media/on.png", "enabled": True})
        self.store.create(
            {"media_url": "/media/expired.png", "enabled": True, "active_until": "2000-01-01"}
        )
        eligible = self.store.list_eligible()
        urls = {item["media_url"] for item in eligible}
        self.assertEqual(urls, {"/media/on.png"})

    def test_update_and_delete(self) -> None:
        item = self.store.create({"media_url": "/media/a.png"})
        updated = self.store.update(item["id"], {"enabled": True, "hold_seconds": 15})
        self.assertTrue(updated["enabled"])
        self.assertEqual(updated["hold_seconds"], 15)
        self.assertTrue(self.store.delete(item["id"]))
        self.assertIsNone(self.store.get(item["id"]))

    def test_mirror_from_display_item(self) -> None:
        mirrored = self.store.mirror_from_display_item(
            {"id": 7, "name": "Promo", "image_url": "/media/p.png", "active_from": "", "active_until": ""}
        )
        self.assertIsNotNone(mirrored)
        self.assertFalse(mirrored["enabled"])
        self.assertEqual(mirrored["source_item_id"], 7)
        self.assertEqual(mirrored["media_url"], "/media/p.png")
        # 重复来源不重建
        self.assertIsNone(
            self.store.mirror_from_display_item({"id": 7, "image_url": "/media/p.png"})
        )
        # 纯文字无图跳过
        self.assertIsNone(
            self.store.mirror_from_display_item({"id": 8, "title": "text only"})
        )

if __name__ == "__main__":
    unittest.main()
