import unittest
from unittest.mock import patch

from cloud_clients import step2_analyze_with_audio_llm
from config import MIDTERM_ENG_SAMPLE
from scoring import apply_scores, pace_verdict


class ScoringTests(unittest.TestCase):
    def test_scores_follow_rubric_levels_and_measured_pace(self):
        report = {
            "scores": {"clarity_score": 23, "grammar_score": 7},
            "rubric_observations": {
                "clarity": {"level": 2, "note": "Every word is understandable."},
                "grammar": {"level": 1, "note": "The verb tense slipped once."},
                "structure": {
                    "focus": {"level": 2, "strength": "high", "note": "The purpose is clear throughout."},
                    "development": {"level": 1, "strength": "low", "note": "Mentions an example briefly."},
                    "flow": {"level": 0, "note": "No connection between the ideas is discernible."},
                },
            },
        }
        result = apply_scores(report, {"duration_s": 40, "speech_s": 34}, "word " * 100, "natural")
        self.assertEqual(result["scores"], {
            "clarity_score": 82, "grammar_score": 63, "fluency_score": 100, "structure_score": 41,
        })
        self.assertEqual(result["scoring"]["structure"]["flow"]["points"], 0)
        self.assertEqual(result["scoring"]["pace"], {"wpm": 150, "low": 130, "high": 160})
        apply_scores(report, {"duration_s": 40, "speech_s": 34}, "word " * 100, "slow")
        self.assertEqual(report["scores"]["fluency_score"], 80)
        self.assertIn("above the selected target", pace_verdict(150, "slow", 40, 1, "en"))

    def test_short_or_unscorable_evidence_has_no_fabricated_scores(self):
        report = {"rubric_observations": {
            "clarity": {"level": True, "note": "Invalid level"},
            "grammar": {"level": 2, "note": "No clear errors."},
            "structure": {"focus": {"level": 2, "note": "An example from the excerpt"}},
        }}
        apply_scores(report, {"duration_s": 5, "speech_s": 4}, "word " * 10, "natural")
        self.assertEqual(report["scores"], {
            "clarity_score": None, "grammar_score": 82, "fluency_score": None, "structure_score": None,
        })
        apply_scores(report, {"duration_s": 40, "speech_s": 34}, "word " * 100, "unrestricted")
        self.assertIsNone(report["scores"]["fluency_score"])
        self.assertIsNone(report["scores"]["structure_score"])
        self.assertEqual(report["scoring"]["structure"]["focus"]["points"], 82)

    def test_top_score_requires_separate_transcript_examples_and_enough_audio(self):
        text = (
            "Although distractions feel rewarding, they don’t solve the problem. "
            "When the task feels overwhelming, start with a single step. "
            "For example, before writing your whole report, pick one thing you want "
            "your audience to remember when they leave the room."
        )
        report = {"rubric_observations": {
            "clarity": {"level": 3, "note": "Examples overlap.", "examples": [
                "When the task feels overwhelming", "the task feels overwhelming",
            ]},
            "grammar": {"level": 3, "strength": "high", "note": "Three distinct examples.", "examples": [
                "although distractions feel rewarding", "they don't solve the problem", "before writing your whole report",
            ]},
            "structure": {
                "focus": {"level": 3, "strength": "high", "note": "Quote is not in the transcript.", "examples": ["giving up feels easier"]},
                "development": {"level": 3, "strength": "high", "note": "Gives a concrete example.", "examples": ["pick one thing you want"]},
                "flow": {"level": 2, "note": "Moves from the problem to an example."},
            },
        }}
        apply_scores(report, {"duration_s": 40, "speech_s": 34}, text, "natural")
        self.assertEqual(report["scores"]["clarity_score"], 82)
        self.assertEqual(report["scores"]["grammar_score"], 100)
        self.assertEqual(report["scores"]["structure_score"], 87)
        self.assertEqual(report["scoring"]["structure"]["focus"]["level"], 2)
        self.assertEqual(report["scoring"]["structure"]["focus"]["points"], 82)
        self.assertEqual(report["scoring"]["structure"]["development"]["points"], 97)

        apply_scores(report, {"duration_s": 25, "speech_s": 24}, text, "natural")
        self.assertEqual(report["scores"]["grammar_score"], 82)
        self.assertIsNone(report["scores"]["structure_score"])

    def test_offline_demo_has_scored_structure_breakdown(self):
        transcript = (
            "Hello everyone, today I want to talk about our speech coaching project. "
            "First we build a local server and use a large model to check the audio. "
            "Then we compare different results and show why our design works. "
            "The system gives feedback on pace, pronunciation, grammar and structure."
        )
        acoustics = {
            "duration_s": 140.0,
            "speech_s": 100.0,
            "speech_ratio": 0.71,
            "long_pause_count": 1,
        }
        def analyze(wav_path):
            return step2_analyze_with_audio_llm(
                wav_path=wav_path,
                acoustics=acoustics,
                raw_transcript=transcript,
                confirmed_transcript=transcript,
                user_corrections=[],
                topic="Speech coaching",
                audience="Classmates",
                target_minutes=3,
                style_goal="Natural",
                keywords="",
                target_speed="自然适中",
            )
        with patch("cloud_clients.get_api_key", return_value=""):
            report = analyze(MIDTERM_ENG_SAMPLE)
            custom = analyze(MIDTERM_ENG_SAMPLE.with_name("user-upload.wav"))
        self.assertEqual(report["scoring"]["source"], "offline_demo_rubric")
        self.assertEqual(set(report["scoring"]["structure"]), {"focus", "flow", "development"})
        self.assertTrue(all(isinstance(item["points"], int) for item in report["scoring"]["structure"].values()))
        self.assertIsNotNone(report["scores"]["structure_score"])
        self.assertEqual(custom["scoring"]["source"], "local_measurements")
        self.assertIsNone(custom["scores"]["clarity_score"])
        self.assertIsNone(custom["scores"]["structure_score"])
