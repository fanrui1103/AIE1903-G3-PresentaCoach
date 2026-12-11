"""Keep ASR wording, including stumbles, on Step 1 sentence cards."""
import unittest

from cloud_clients import (
    _duration_coaching_note,
    _finalize_segment,
    _locate_flag_time,
    _realign_segments_to_acoustics,
    _restore_verbatim_segments,
    _stumble_marks,
)
from scoring import pace_verdict


class VerbatimSegmentTests(unittest.TestCase):
    def test_checks_internal_boundaries_even_when_last_timestamp_matches(self):
        segments = [
            {"text": "A sentence", "start_s": 1, "end_s": 5},
            {"text": "Another sentence", "start_s": 5, "end_s": 10},
        ]
        checked = _realign_segments_to_acoustics(segments, {
            "duration_s": 10, "speech_start_s": 1, "speech_end_s": 10,
            "pauses": [{"start_s": 4.82, "end_s": 5.25}],
        })
        self.assertEqual([(s["start_s"], s["end_s"]) for s in checked], [(1, 4.82), (5.25, 10)])
        self.assertTrue(all(not segment["timing_verified"] for segment in checked))

    def test_missing_reversed_and_outside_timestamps_are_not_used_for_playback(self):
        segments = [
            {"text": "First", "start_s": None, "end_s": None},
            {"text": "second", "start_s": 4, "end_s": 3},
            {"text": "third", "start_s": 5, "end_s": 12},
            {"text": "fourth", "start_s": 6, "end_s": 9},
        ]
        checked = _realign_segments_to_acoustics(segments, {"duration_s": 10})
        transcript = "First second third fourth"
        for word in ("First", "second", "third"):
            self.assertIsNone(_locate_flag_time(word, transcript, checked, None))
        self.assertEqual(_locate_flag_time("fourth", transcript, checked, None), (6, 9))

    def test_pronunciation_does_not_guess_which_repeat_to_play(self):
        words = "Ready now ready later"
        segments = [{"text": words, "start_s": 0, "end_s": 10}]
        self.assertIsNone(_locate_flag_time("ready", words, segments, 9, allow_repeated=False))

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

    def test_exact_match_late_in_first_card_does_not_drop_the_start(self):
        raw = "Um, we expect we expect to win."
        segments = _restore_verbatim_segments(raw, [
            {"text": "We expect to win.", "start_s": 0.1, "end_s": 3.4},
        ])
        self.assertEqual([segment["text"] for segment in segments], [raw])
        self.assertTrue(segments[0]["repeat"])
        self.assertEqual((segments[0]["start_s"], segments[0]["end_s"]), (0.1, 3.4))

    def test_gaps_and_unmatched_model_text_do_not_change_the_raw_wording(self):
        raw = "Okay. We can start. Um, we adjust the plan. Thanks!"
        segments = _restore_verbatim_segments(raw, [
            {"text": "We can start.", "start_s": 0, "end_s": 2},
            {"text": "Completely unrelated claim.", "start_s": 2, "end_s": 3},
            {"text": "We adjust the plan.", "start_s": 3, "end_s": 5},
        ])
        self.assertEqual([segment["text"] for segment in segments], [
            "Okay. We can start.", "Um, we adjust the plan. Thanks!",
        ])
        self.assertEqual([segment["id"] for segment in segments], [0, 1])
        self.assertEqual([segment["start_s"] for segment in segments], [0, 3])

    def test_single_word_alignment_keeps_timestamps(self):
        segments = _restore_verbatim_segments("Yes. No.", [
            {"text": "Yes", "start_s": 0, "end_s": 1},
            {"text": "No", "start_s": 1, "end_s": 2},
        ])
        self.assertEqual([segment["text"] for segment in segments], ["Yes.", "No."])
        self.assertEqual([segment["start_s"] for segment in segments], [0, 1])

    def test_without_anchors_uses_raw_sentences(self):
        for model_segments in (None, [], [{"text": "Something different."}]):
            with self.subTest(model_segments=model_segments):
                segments = _restore_verbatim_segments("Okay. Thank you!", model_segments)
                self.assertEqual([segment["text"] for segment in segments], ["Okay.", "Thank you!"])
                self.assertTrue(all(segment["start_s"] is None for segment in segments))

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

    def test_asr_candidate_preserves_the_original_and_the_spoken_repetition(self):
        original = "I am we expect we expect to win."
        segment = _restore_verbatim_segments(original, [{
            "text": original,
            "start_s": 0,
            "end_s": 3.79,
            "asr_review": {"heard": "I am", "candidate": "Um,", "reason": "Check the opening sound."},
        }])[0]
        self.assertEqual(segment["text"], original)
        self.assertTrue(segment["repeat"])
        self.assertEqual(segment["asr_review"]["suggestion"], "Um, we expect we expect to win.")
        self.assertEqual(_finalize_segment(segment)["asr_review"], segment["asr_review"])

    def test_asr_review_requires_a_unique_exact_phrase_and_may_omit_a_candidate(self):
        original = "OK we can start although we're just apply a thank you"
        for text, heard in ((original, "we adjust the plan"), (original + " apply", "apply")):
            with self.subTest(heard=heard):
                segment = _finalize_segment({"text": text, "asr_review": {"heard": heard, "candidate": "plan"}})
                self.assertNotIn("asr_review", segment)

        segment = _finalize_segment({
            "text": original,
            "asr_review": {"heard": "although we're just apply a", "candidate": None},
        })
        self.assertEqual(segment["text"], original)
        self.assertEqual(segment["asr_review"]["suggestion"], "")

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
