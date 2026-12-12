from __future__ import annotations

import unittest
from unittest.mock import patch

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

    def test_replay_and_preview_do_not_suppress_new_automatic_play(self):
        pool = [{**MEDIA[0], "midinsert_cooldown_minutes": 0, "insert_placement": "midinsert"}]
        store = make_store(pool)
        self.addCleanup(store.close)
        self.assertTrue(play(store, "A", 120)["display"]["midinsert_active"])
        store.finish_midinsert()
        play(store, "B", 10)
        self.assertTrue(play(store, "A", 120)["display"]["midinsert_active"])
        store.finish_midinsert()
        play(store, "C", 10)
        store.preview_midinsert(pool[0])
        store.update_display({"control_mode": "auto"})
        self.assertTrue(play(store, "C", 120)["display"]["midinsert_active"])
        store.finish_midinsert()
        play(store, "C", 199)
        play(store, "C", 0)
        self.assertTrue(play(store, "C", 120)["display"]["midinsert_active"])

    def test_switch_off(self) -> None:
        store = make_store(MEDIA)
        store.update_config({"midinsert_enabled": False})
        play(store, "A", 120.0)
        self.assertFalse(store.snapshot()["display"]["midinsert_active"])
        store.close()

    @patch("app.state_store.time.monotonic")
    def test_each_item_has_its_own_cooldown(self, clock):
        clock.return_value = 100
        pool = [
            {**MEDIA[0], "midinsert_cooldown_minutes": 30},
            {**MEDIA[0], "id": 2, "media_url": "/media/b.png", "midinsert_cooldown_minutes": 1},
        ]
        store = make_store(pool)
        self.addCleanup(store.close)
        self.assertEqual(play(store, "A", 120)["display"]["midinsert_media_id"], 1)
        store.finish_midinsert()
        self.assertEqual(play(store, "B", 120)["display"]["midinsert_media_id"], 2)
        store.finish_midinsert()
        self.assertFalse(play(store, "C", 120)["display"]["midinsert_active"])
        clock.return_value = 160
        self.assertEqual(play(store, "C", 121)["display"]["midinsert_media_id"], 2)

    @patch("app.state_store.time.monotonic")
    def test_cooldown_is_shared_across_tracks_and_ignores_preview(self, clock) -> None:
        clock.return_value = 100
        store = make_store(MEDIA)
        self.addCleanup(store.close)
        self.assertTrue(play(store, "A", 120)["display"]["midinsert_active"])
        clock.return_value = 105
        store.finish_midinsert()
        clock.return_value = 1899
        self.assertFalse(play(store, "B", 120)["display"]["midinsert_active"])
        self.assertTrue(store.preview_midinsert(MEDIA[0])["display"]["midinsert_active"])
        store.update_display({"control_mode": "auto"})
        self.assertFalse(play(store, "C", 120)["display"]["midinsert_active"])
        clock.return_value = 1900
        self.assertTrue(play(store, "C", 121)["display"]["midinsert_active"])
        store.finish_midinsert()
        store._display_item_provider = lambda: [{**MEDIA[0], "midinsert_cooldown_minutes": 0}]
        self.assertTrue(play(store, "D", 120)["display"]["midinsert_active"])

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
