from __future__ import annotations

import unittest

from app.state_store import StateStore

def make_store(pool):
    store = StateStore(config_path=None, display_item_provider=lambda: pool)
    store.update_config(
        {
            "midinsert_enabled": True,
            "insert_min_song_seconds": 60,
            "insert_at_percent": 50,
            "duration_min_seconds": 30,
            "duration_max_seconds": 1800,
            "insert_hold_seconds": 20,
        }
    )
    return store

def play(store, title, position, duration=200.0):
    return store.update_track(
        {
            "title": title,
            "artist": "X",
            "album": "Y",
            "playback_status": "playing",
            "position": position,
            "duration": duration,
        }
    )

MEDIA = [
    {"id": 1, "media_url": "/media/a.png", "media_type": "image", "media_width": 1200, "media_height": 900, "display_seconds": 5},
]

class MidInsertStateMachineTestCase(unittest.TestCase):
    def tearDown(self) -> None:
        pass

    def test_no_trigger_before_threshold(self) -> None:
        store = make_store(MEDIA)
        play(store, "A", 40.0)
        self.assertFalse(store.snapshot()["display"]["midinsert_active"])
        store.close()

    def test_trigger_at_threshold(self) -> None:
        store = make_store(MEDIA)
        play(store, "A", 120.0)
        d = store.snapshot()["display"]
        self.assertTrue(d["midinsert_active"])
        self.assertEqual(d["midinsert_media_url"], "/media/a.png")
        self.assertEqual(float(d["midinsert_aspect"]), 4 / 3)
        self.assertEqual(d["midinsert_size"], "medium")
        store.close()

    def test_once_per_song(self) -> None:
        store = make_store(MEDIA)
        play(store, "A", 120.0)
        # 人工结束当前插播，再推进同曲，不应再次触发
        store.finish_midinsert()
        self.assertFalse(store.snapshot()["display"]["midinsert_active"])
        play(store, "A", 150.0)
        self.assertFalse(store.snapshot()["display"]["midinsert_active"])
        store.close()

    def test_switch_off(self) -> None:
        store = make_store(MEDIA)
        store.update_config({"midinsert_enabled": False})
        play(store, "A", 120.0)
        self.assertFalse(store.snapshot()["display"]["midinsert_active"])
        store.close()

    def test_dirty_duration_skipped(self) -> None:
        store = make_store(MEDIA)
        play(store, "Long", 140.0, duration=2451.0)
        self.assertFalse(store.snapshot()["display"]["midinsert_active"])
        store.close()

    def test_short_song_skipped(self) -> None:
        store = make_store(MEDIA)
        play(store, "Short", 40.0, duration=50.0)
        self.assertFalse(store.snapshot()["display"]["midinsert_active"])
        store.close()

    def test_empty_pool_silent(self) -> None:
        store = make_store([])
        play(store, "A", 120.0)
        self.assertFalse(store.snapshot()["display"]["midinsert_active"])
        store.close()

    def test_finish_returns_to_normal(self) -> None:
        store = make_store(MEDIA)
        play(store, "A", 120.0)
        self.assertTrue(store.snapshot()["display"]["midinsert_active"])
        store.finish_midinsert()
        d = store.snapshot()["display"]
        self.assertFalse(d["midinsert_active"])
        self.assertEqual(d["midinsert_media_url"], "")
        store.close()

    def test_cross_song_new_track_right_side_updates(self) -> None:
        store = make_store(MEDIA)
        play(store, "A", 120.0)
        self.assertTrue(store.snapshot()["display"]["midinsert_active"])
        # 换到新曲：插播仍在（跨曲延续），右侧曲名跟新曲
        play(store, "B", 10.0)
        d = store.snapshot()
        self.assertTrue(d["display"]["midinsert_active"])
        self.assertEqual(d["track"]["title"], "B")
        store.close()

if __name__ == "__main__":
    unittest.main()
