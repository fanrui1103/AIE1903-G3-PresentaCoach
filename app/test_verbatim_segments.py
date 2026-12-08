"""Keep ASR wording, including stumbles, on Step 1 sentence cards."""
import unittest

from cloud_clients import (
    _duration_coaching_note,
    _finalize_segment,
    _restore_verbatim_segments,
    _stumble_marks,
)
from scoring import pace_verdict


class VerbatimSegmentTests(unittest.TestCase):
    def test_restore_puts_repeated_words_back_when_omni_tidies_them(self):
        verbatim = (
            "Second, we expect we expect perfection. "
            "Third, we are surrounded by distractions."
        )
        segments = _restore_verbatim_segments(
            verbatim,
            [
                {"text": "Second, we expect perfection.", "start_s": 88, "end_s": 93, "uncertain": False},
                {"text": "Third, we are surrounded by distractions.", "start_s": 94, "end_s": 100},
            ],
        )
        self.assertIn("we expect we expect", segments[0]["text"])
        self.assertTrue(segments[0]["repeat"])
        self.assertIn("we expect", segments[0]["repeat_fix"])
        self.assertNotIn("we expect we expect", segments[0]["repeat_fix"])
        self.assertFalse(segments[1]["repeat"])

    def test_near_repeat_improve_then_improves_gets_a_clean_fix(self):
        marks = _stumble_marks("It starts messy, then improve, then improves")
        self.assertTrue(marks["repeat"])
        self.assertIn("then improves", marks["repeat_fix"])
        self.assertNotIn("improve, then improves", marks["repeat_fix"])

        seg = _finalize_segment({
            "text": "It starts messy, then improve, then improves",
            "uncertain": True,
            "candidates": [
                "It starts messy, then improves, then improves.",
                "It starts messy, then improve, then improves.",
            ],
            "reason": "The verb improve is likely intended to be improves.",
        })
        self.assertTrue(seg["repeat"])
        self.assertFalse(seg["uncertain"])
        self.assertEqual(len(seg["candidates"]), 1)
        self.assertIn("then improves", seg["candidates"][0])
        self.assertNotIn("improve, then", seg["candidates"][0])

    def test_stumble_marks_ignore_single_uh(self):
        marks = _stumble_marks("Uh, first we build a local server.")
        self.assertFalse(marks["repeat"])
        self.assertFalse(marks["filler"])

    def test_short_take_asks_for_more_content_not_compression(self):
        note = _duration_coaching_note({"duration_s": 140.75}, 5.0)
        self.assertIn("内容偏短", note)
        self.assertIn("禁止", note)
        verdict = pace_verdict(111.7, "自然适中 (约 130–160 词/分)", 140.75, 5.0, "zh-Hans")
        self.assertIn("内容偏短", verdict)
        self.assertIn("不要压缩时间", verdict)


if __name__ == "__main__":
    unittest.main()
