import unittest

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
