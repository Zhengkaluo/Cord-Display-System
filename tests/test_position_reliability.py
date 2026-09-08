import unittest

from app.position_reliability import (
    REASON_EXCEEDS,
    REASON_MISSING,
    REASON_OUT_OF_RANGE,
    evaluate_position_reliability,
    format_skip_log,
)

class PositionReliabilityTestCase(unittest.TestCase):
    def test_reliable_normal_track(self):
        reliable, reason = evaluate_position_reliability(120.0, 240.0, 30, 1800)
        self.assertTrue(reliable)
        self.assertIsNone(reason)

    def test_missing_values(self):
        for pos, dur in ((None, 240.0), (120.0, None), (0, 240.0), (120.0, 0)):
            reliable, reason = evaluate_position_reliability(pos, dur, 30, 1800)
            self.assertFalse(reliable)
            self.assertEqual(reason, REASON_MISSING)

    def test_position_exceeds_duration(self):
        reliable, reason = evaluate_position_reliability(170.0, 141.0, 30, 1800)
        self.assertFalse(reliable)
        self.assertEqual(reason, REASON_EXCEEDS)

    def test_tolerance_allows_small_overshoot(self):
        reliable, _ = evaluate_position_reliability(141.5, 140.0, 30, 1800)
        self.assertTrue(reliable)

    def test_duration_out_of_range(self):
        low, reason_low = evaluate_position_reliability(5.0, 10.0, 30, 1800)
        self.assertFalse(low)
        self.assertEqual(reason_low, REASON_OUT_OF_RANGE)
        high, reason_high = evaluate_position_reliability(100.0, 2451.0, 30, 1800)
        self.assertFalse(high)
        self.assertEqual(reason_high, REASON_OUT_OF_RANGE)

    def test_skip_log_format(self):
        line = format_skip_log(REASON_OUT_OF_RANGE, 140.0, 2451.0, 30, 1800, 'Lonely God')
        self.assertIn("[INSERT-SKIP]", line)
        self.assertIn("reason=duration_out_of_range", line)
        self.assertIn("position=140.0", line)
        self.assertIn("duration=2451.0", line)
        self.assertIn('title="Lonely God"', line)

    def test_skip_log_escapes_quotes(self):
        line = format_skip_log(REASON_MISSING, None, None, 30, 1800, 'A "quoted" name')
        self.assertNotIn('"quoted"', line)
        self.assertIn("position=none", line)

if __name__ == "__main__":
    unittest.main()
