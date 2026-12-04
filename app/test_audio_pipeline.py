"""Unit tests for audio quality, word timing, and sentence scoring."""
import unittest

import numpy as np

from acoustic_metrics import assess_audio_quality
from alignment import (
    build_word_timings,
    compare_script_to_transcript,
    extract_provider_word_timings,
    phrase_time,
    word_match_score,
)


class AudioPipelineTests(unittest.TestCase):
    def test_audio_quality_detects_clipping_and_silence(self):
        sr = 16000
        clipped = np.ones(sr, dtype=np.float32) * 1.2
        clipped_quality = assess_audio_quality(np.clip(clipped, -1.0, 1.0), sr)
        self.assertIn("clipping", clipped_quality["issues"])

        silence_quality = assess_audio_quality(np.zeros(sr, dtype=np.float32), sr)
        self.assertIn("low_volume", silence_quality["issues"])
        self.assertIn("mostly_silent", silence_quality["issues"])

    def test_word_timings_and_phrase_lookup(self):
        segments = [
            {"text": "Good morning everyone welcome today", "start_s": 0.0, "end_s": 2.4}
        ]
        acoustics = {
            "pauses": [{"start_s": 1.2, "end_s": 1.45}],
            "quality": {"score": 92},
        }
        words = build_word_timings(segments, acoustics)
        self.assertEqual(len(words), 5)
        self.assertTrue(all(word["end_s"] > word["start_s"] for word in words))
        bounds = phrase_time("morning everyone", words)
        self.assertIsNotNone(bounds)
        self.assertGreaterEqual(bounds[0], words[1]["start_s"])
        self.assertLessEqual(bounds[1], words[2]["end_s"])
        fuzzy = phrase_time("model", [{"normalized": "mold", "start_s": 2.0, "end_s": 2.4}])
        self.assertEqual(fuzzy, (2.0, 2.4))

    def test_script_and_sentence_word_scores(self):
        comparison = compare_script_to_transcript(
            "Good morning everyone today",
            "Good morning everyone today",
        )
        self.assertEqual(comparison["coverage"], 1.0)
        self.assertEqual(word_match_score("good morning everyone", "good morning every one")["score"], 66.7)

    def test_provider_word_annotations_are_parsed(self):
        words = extract_provider_word_timings(
            {
                "words": [
                    {"text": "Hello", "start_ms": 120, "end_ms": 480, "score": 0.91},
                    {"word": "everyone", "start_time": 0.52, "end_time": 0.97},
                ]
            }
        )
        self.assertEqual([word["word"] for word in words], ["Hello", "everyone"])
        self.assertAlmostEqual(words[0]["confidence"], 0.91)


if __name__ == "__main__":
    unittest.main()
