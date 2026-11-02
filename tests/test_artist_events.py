from __future__ import annotations

import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import date
from pathlib import Path

from app.artist_events import ArtistEventStore, ArtistEventValidationError, artist_name_candidates, normalize_artist_name


class ArtistEventStoreTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temporary.name) / "events.db"
        self.store = ArtistEventStore(self.database_path)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_name_normalization_and_collaboration_split(self) -> None:
        self.assertEqual(normalize_artist_name("  CHILDＳ!  "), "childs")
        self.assertEqual(artist_name_candidates("Childs feat. Yui / Guest"), {"childs feat yui guest", "childs", "yui", "guest"})

    def test_past_event_remains_active_and_aliases_match(self) -> None:
        saved = self.store.create({"artist_name": "Childs", "aliases": ["孩子乐队"], "event_date": "2000-09-20", "venue": "A Hall"})
        for today in (date(1999, 1, 1), date(2026, 11, 2), date(2099, 1, 1)):
            with self.subTest(today=today):
                self.assertEqual(self.store.find_match("Yui & 孩子乐队", today)["id"], saved["id"])
                self.assertEqual(self.store.find_match("Childs feat. Yui", today)["id"], saved["id"])

    def test_removed_fields_are_not_configurable(self) -> None:
        saved = self.store.create({"artist_name": "X", "event_date": "2000-01-01"})
        for field in ("active_from", "active_until", "priority"):
            self.assertNotIn(field, saved)
            with self.assertRaises(ArtistEventValidationError):
                self.store.update(saved["id"], {field: 0 if field == "priority" else "2026-11-02"})

    def test_legacy_date_and_priority_columns_are_ignored(self) -> None:
        saved = self.store.create({"artist_name": "X", "event_date": "2000-01-01"})
        with closing(sqlite3.connect(self.database_path)) as connection, connection:
            connection.execute("UPDATE artist_events SET active_from='2099-01-01', active_until='2000-01-01', priority=-100 WHERE id=?", (saved["id"],))
        self.assertEqual(self.store.find_match("X")["id"], saved["id"])

    def test_disabled_event_does_not_match(self) -> None:
        saved = self.store.create({"artist_name": "Radiohead", "event_date": "2000-01-01", "enabled": False})
        self.assertIsNone(self.store.find_match("Radiohead"))
        self.store.update(saved["id"], {"enabled": True})
        self.assertIsNotNone(self.store.find_match("Radiohead"))
        self.store.delete(saved["id"])
        self.assertIsNone(self.store.find_match("Radiohead"))

    def test_duplicate_fallback_is_latest_edited(self) -> None:
        first = self.store.create({"artist_name": "X", "event_date": "2000-01-01"})
        second = self.store.create({"artist_name": "X", "event_date": "1999-01-01"})
        self.assertEqual(self.store.find_match("X")["id"], second["id"])
        self.store.update(first["id"], {"venue": "Edited"})
        self.assertEqual(self.store.find_match("X")["id"], first["id"])


if __name__ == "__main__":
    unittest.main()
