import unittest
from unittest.mock import patch

from cloud_clients import step2_analyze_with_audio_llm
from config import MIDTERM_ENG_SAMPLE
from scoring import apply_scores, ground_delivery_critique, pace_verdict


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
            "clarity_score": 74, "grammar_score": 52, "fluency_score": 90, "structure_score": 45,
        })
        self.assertEqual(result["scoring"]["structure"]["flow"]["points"], 15)
        self.assertEqual(result["scoring"]["pace"]["wpm"], 150)
        self.assertEqual(result["scoring"]["pace"]["low"], 130)
        self.assertEqual(result["scoring"]["pace"]["high"], 160)
        apply_scores(report, {"duration_s": 40, "speech_s": 34}, "word " * 100, "slow")
        self.assertEqual(report["scores"]["fluency_score"], 74)
        self.assertIn("above the selected target", pace_verdict(150, "slow", 40, 1, "en"))

    def test_short_or_unscorable_evidence_has_no_fabricated_scores(self):
        report = {"rubric_observations": {
            "clarity": {"level": True, "note": "Invalid level"},
            "grammar": {"level": 2, "note": "No clear errors."},
            "structure": {"focus": {"level": 2, "note": "An example from the excerpt"}},
        }}
        apply_scores(report, {"duration_s": 5, "speech_s": 4}, "word " * 10, "natural")
        self.assertEqual(report["scores"], {
            "clarity_score": None, "grammar_score": 74, "fluency_score": None, "structure_score": None,
        })
        apply_scores(report, {"duration_s": 40, "speech_s": 34}, "word " * 100, "unrestricted")
        self.assertIsNone(report["scores"]["fluency_score"])
        self.assertIsNone(report["scores"]["structure_score"])
        self.assertEqual(report["scoring"]["structure"]["focus"]["points"], 74)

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
        self.assertEqual(report["scores"]["clarity_score"], 74)
        self.assertEqual(report["scores"]["grammar_score"], 97)
        self.assertEqual(report["scoring"]["language"]["grammar"]["level"], 3)
        self.assertEqual(report["scores"]["structure_score"], 80)
        self.assertEqual(report["scoring"]["structure"]["focus"]["level"], 2)
        self.assertEqual(report["scoring"]["structure"]["focus"]["points"], 74)
        self.assertEqual(report["scoring"]["structure"]["development"]["level"], 3)
        self.assertEqual(report["scoring"]["structure"]["development"]["points"], 92)
        self.assertLessEqual(report["scoring"]["language"]["clarity"]["level"], 2)

        apply_scores(report, {"duration_s": 25, "speech_s": 24}, text, "natural")
        self.assertEqual(report["scores"]["grammar_score"], 97)
        self.assertEqual(report["scores"]["structure_score"], 80)

    def test_flat_short_rehearsal_cannot_get_near_perfect_scores(self):
        text = (
            "Although distractions feel rewarding, they don’t solve the problem. "
            "When the task feels overwhelming, start with a single step. "
            "For example, before writing your whole report, pick one thing you want "
            "your audience to remember when they leave the room."
        )
        text = text + (" extra" * (258 - len(text.split())))
        report = {"rubric_observations": {
            "clarity": {"level": 3, "strength": "mid", "note": "Clear throughout.", "examples": [
                "Although distractions feel rewarding", "When the task feels overwhelming",
            ]},
            "grammar": {"level": 3, "strength": "mid", "note": "Varied sentences.", "examples": [
                "although distractions feel rewarding", "they don't solve the problem",
            ]},
            "structure": {
                "focus": {"level": 3, "strength": "high", "note": "Purpose is clear.", "examples": ["start with a single step"]},
                "development": {"level": 3, "strength": "high", "note": "Gives a concrete example.", "examples": ["pick one thing you want"]},
                "flow": {"level": 3, "note": "Moves from the problem to an example.", "examples": ["When the task feels overwhelming"]},
            },
        }}
        apply_scores(
            report,
            {
                "duration_s": 140.75,
                "speech_s": 100.0,
                "f0_std_hz": 12.0,
                "f0_mean_hz": 125.0,
                "actual_wpm": 110.0,
                "word_count": 258,
                "target_minutes": 5.0,
            },
            text,
            "自然适中",
            5.0,
        )
        self.assertEqual(report["scores"]["clarity_score"], 92)
        self.assertEqual(report["scores"]["grammar_score"], 92)
        self.assertEqual(report["scoring"]["language"]["grammar"]["level"], 3)
        self.assertEqual(report["scores"]["structure_score"], 86)
        self.assertEqual(report["scoring"]["structure"]["flow"]["level"], 3)
        self.assertEqual(report["scoring"]["structure"]["development"]["level"], 2)
        self.assertNotIn("半音", report["scoring"]["language"]["grammar"]["note"])
        self.assertIn("半音", report["scoring"]["language"]["clarity"]["note"])
        self.assertNotIn("重点对齐", report["scoring"]["language"]["clarity"]["note"])
        self.assertEqual(report["scoring"]["language"]["clarity"]["level"], 3)
        self.assertIn("Clear throughout", report["scoring"]["language"]["clarity"]["note"])
        self.assertFalse(report["scoring"]["language"]["clarity"]["capped"])
        self.assertEqual(report["scores"]["fluency_score"], 74)

    def test_bare_integer_structure_levels_still_score_a_long_take(self):
        report = {"rubric_observations": {
            "clarity": {"level": 2, "note": "Clear."},
            "grammar": {"level": 2, "note": "Clear sentences."},
            "structure": {"focus": 2, "flow": 2, "development": 2},
        }}
        apply_scores(
            report,
            {"duration_s": 140.75, "speech_s": 100, "f0_std_hz": 24.1, "actual_wpm": 110},
            "word " * 80,
            "自然适中",
            5,
        )
        self.assertEqual(report["scores"]["structure_score"], 68)
        self.assertEqual(report["scoring"]["structure_gap"], "ok")
        self.assertEqual(report["scoring"]["structure"]["flow"]["points"], 68)
        self.assertIn("没有写理由", report["scoring"]["structure"]["flow"]["note"])
        self.assertNotIn("连接词", report["scoring"]["structure"]["flow"]["note"])
        self.assertEqual(set(report["scoring"]["structure"]), {"focus", "flow", "development"})

    def test_chinese_gloss_does_not_cancel_a_real_level_three_quote(self):
        text = (
            "Instead of saying work on my project, say write the first three sentences. "
            "It starts messy, then improves. "
            "Morning everyone. Today I want to talk about procrastination. "
            "So why do we procrastinate? There are three common reasons. "
            "First, the task is vague. Second, we expect perfection. Third, we are surrounded by distractions."
        )
        report = {"rubric_observations": {
            "clarity": {"level": 2, "strength": "mid", "note": "Clear enough."},
            "grammar": {"level": 3, "strength": "high", "note": "Varied.", "examples": [
                "‘Instead of saying work on my project, say write the first three sentences.’ — 使用祈使句。",
                "‘It starts messy, then improves.’ — 简单句。",
            ]},
            "structure": {
                "focus": {"level": 3, "strength": "high", "note": "The point is clear.", "examples": [
                    "‘Morning everyone. Today I want to talk about procrastination.’ — 开门见山。",
                    "‘So why do we procrastinate? There are three common reasons.’ — 过渡。",
                ]},
                "flow": {"level": 3, "strength": "high", "note": "The order is easy.", "examples": [
                    "‘First, the task is vague... Second, we expect perfection... Third, we are surrounded by distractions.’ — 分点。",
                ]},
                "development": {"level": 2, "strength": "mid", "note": "The examples are short."},
            },
        }}
        apply_scores(report, {"duration_s": 140, "speech_s": 100, "f0_std_hz": 24.1, "f0_mean_hz": 125}, text, "自然适中", 5)
        self.assertEqual(report["scoring"]["language"]["grammar"]["level"], 3)
        self.assertEqual(report["scores"]["grammar_score"], 92)
        self.assertEqual(report["scoring"]["structure"]["focus"]["level"], 3)
        self.assertEqual(report["scoring"]["structure"]["focus"]["points"], 97)
        self.assertEqual(report["scoring"]["structure"]["flow"]["points"], 97)
        self.assertEqual(report["scores"]["structure_score"], 89)
        self.assertEqual(report["scores"]["clarity_score"], 74)

    def test_flat_pitch_does_not_raise_a_low_score_or_touch_grammar(self):
        spoken = "It starts messy, then improve, then improves. " + ("detail " * 30)
        confirmed = "It starts messy, then improves. " + ("detail " * 30)
        report = {"rubric_observations": {
            "clarity": {"level": 2, "strength": "low", "note": "Understandable but flat."},
            "grammar": {"level": 3, "strength": "high", "note": "Looks varied after editing.", "examples": [
                "It starts messy", "then improves",
            ]},
            "structure": {
                "focus": {"level": 2, "strength": "high", "note": "The topic is clear."},
                "flow": {"level": 2, "note": "The order is clear."},
                "development": {"level": 2, "note": "There is enough detail."},
            },
        }}
        apply_scores(
            report,
            {"duration_s": 40, "speech_s": 30, "f0_std_hz": 24.1, "f0_mean_hz": 125.5, "long_pause_count": 2},
            confirmed,
            "自然适中",
            5,
            spoken_transcript=spoken,
        )
        self.assertEqual(report["scores"]["clarity_score"], 68)
        self.assertNotIn("半个八度", report["scoring"]["language"]["clarity"]["note"])
        self.assertEqual(report["scores"]["grammar_score"], 74)
        self.assertEqual(report["scores"]["structure_score"], 76)
        self.assertNotIn("半音", report["scoring"]["language"]["grammar"]["note"])
        self.assertIn("不同的句式", report["scoring"]["language"]["grammar"]["note"])
        self.assertEqual(report["scoring"]["grammar_basis"], "confirmed")
        self.assertFalse(report["scoring"]["spoken_inflection_slip"])
        self.assertIn("确认稿", report["scoring"]["revised_script_note"])

        dirty = "It starts messy, then improve, then improves. " + ("detail " * 30)
        apply_scores(
            report,
            {"duration_s": 40, "speech_s": 30, "f0_std_hz": 24.1, "f0_mean_hz": 125.5, "long_pause_count": 2},
            dirty,
            "自然适中",
            5,
            spoken_transcript=confirmed,
        )
        self.assertEqual(report["scores"]["grammar_score"], 70)
        self.assertTrue(report["scoring"]["spoken_inflection_slip"])
        self.assertIn("两种词形", report["scoring"]["language"]["grammar"]["note"])

    def test_ordinary_pitch_is_not_flat_and_narrow_pitch_only_lowers_clarity(self):
        text = "Today I want to explain the result and the results are different. " + ("detail " * 40)
        report = {"rubric_observations": {
            "clarity": {"level": 2, "strength": "high", "note": "Easy to follow."},
            "grammar": {"level": 2, "strength": "mid", "note": "The sentences are sound."},
        }}
        apply_scores(
            report,
            {"duration_s": 40, "speech_s": 30, "f0_std_hz": 24.1, "f0_mean_hz": 125},
            text,
            "自然适中",
            5,
        )
        self.assertEqual(report["scores"]["clarity_score"], 80)
        self.assertFalse(report["scoring"]["spoken_inflection_slip"])

        apply_scores(
            report,
            {"duration_s": 40, "speech_s": 30, "f0_std_hz": 8.0, "f0_mean_hz": 180, "f0_semitone_range": 2.4},
            text,
            "自然适中",
            5,
        )
        self.assertEqual(report["scores"]["clarity_score"], 74)
        self.assertEqual(report["scores"]["grammar_score"], 74)
        self.assertIn("半个八度", report["scoring"]["language"]["clarity"]["note"])
        self.assertNotIn("半音", report["scoring"]["language"]["grammar"]["note"])

    def test_grammar_rules_are_general_and_ignore_normal_plurals(self):
        clean = "The result and the results are both useful. A university student used to use this method."
        report = {"rubric_observations": {
            "grammar": {"level": 3, "strength": "high", "note": "Varied.", "examples": [
                "The result and the results are both useful.",
                "A university student used to use this method.",
            ]},
        }}
        apply_scores(report, {"duration_s": 40, "speech_s": 30}, clean, "自然适中", 5)
        self.assertEqual(report["scoring"]["grammar_issues"], [])
        self.assertEqual(report["scoring"]["language"]["grammar"]["level"], 2)

        cases = {
            "He go to class and they goes home.": 66,
            "We did finished the demo.": 70,
        }
        for text, expected in cases.items():
            scored = {"rubric_observations": {
                "grammar": {"level": 3, "strength": "high", "note": "Looks fine.", "examples": [text, "another sentence here"]},
            }}
            apply_scores(scored, {"duration_s": 40, "speech_s": 30}, text, "自然适中", 5)
            self.assertEqual(scored["scores"]["grammar_score"], expected, text)
            self.assertTrue(scored["scoring"]["grammar_issues"], text)

        minor = (
            "Although I brought an book, the example was clear. "
            "When I saw a apple, I used it in the talk."
        )
        scored = {"rubric_observations": {
            "grammar": {"level": 3, "strength": "high", "note": "Varied.", "examples": [
                "Although I brought an book, the example was clear.",
                "When I saw a apple, I used it in the talk.",
            ]},
        }}
        apply_scores(scored, {"duration_s": 40, "speech_s": 30}, minor, "自然适中", 5)
        self.assertEqual(scored["scoring"]["language"]["grammar"]["level"], 3)
        self.assertEqual(scored["scores"]["grammar_score"], 88)
        self.assertEqual(scored["scoring"]["language"]["grammar"]["deduction"], 4)

    def test_hypotheticals_and_emphatic_did_keep_their_grammar_score(self):
        cases = (
            ("If I were you, I would wait.", 74, []),
            ("I wish she really were here.", 74, []),
            ("We did indeed finish on time.", 74, []),
            ("We did succeed and they did proceed.", 74, []),
            ("I did detailed research before the talk.", 74, []),
            ("They asked whether I did. Finished slides were on the desk.", 74, []),
            ("Did finished products pass inspection?", 74, []),
            ("Why did finished products pass inspection?", 74, []),
            ("Did they finished the demo?", 70, ["did 后面又用了过去式"]),
            ("They was ready for the talk.", 70, ["主谓不一致"]),
            ("We did indeed finished on time.", 70, ["did 后面又用了过去式"]),
            ("We didn’t finish on time.", 74, []),
            ("We didn’t finished on time.", 70, ["did 后面又用了过去式"]),
        )
        for sentence, points, issues in cases:
            with self.subTest(sentence=sentence):
                report = {"rubric_observations": {
                    "grammar": {"level": 2, "strength": "mid", "note": "Clear sentences."},
                }}
                apply_scores(report, {"duration_s": 30, "speech_s": 25}, sentence, "")
                self.assertEqual(report["scores"]["grammar_score"], points)
                self.assertEqual(report["scoring"]["grammar_issues"], issues)

    def test_grammar_deductions_accumulate_and_do_not_replace_the_base_level(self):
        cases = (
            ("We prepared a outline for today.", 2, 72, 2),
            ("We did finished the demo.", 2, 70, 4),
            ("We did finished the demo. We did started it early.", 2, 66, 8),
            ("We did finished a outline and they was ready.", 2, 64, 10),
            ("They was late. They was quiet. They was confused. They was tired.", 2, 62, 12),
            ("We did finished the demo.", 1, 52, None),
            ("We did finished the demo.", 0, 15, None),
        )
        for sentence, level, points, deduction in cases:
            with self.subTest(sentence=sentence, level=level):
                report = {"rubric_observations": {
                    "grammar": {"level": level, "strength": "mid", "note": "Test evidence."},
                }}
                apply_scores(report, {"duration_s": 30, "speech_s": 25}, sentence, "")
                grammar = report["scoring"]["language"]["grammar"]
                self.assertEqual(report["scores"]["grammar_score"], points)
                self.assertEqual(grammar["level"], level)
                self.assertEqual(grammar.get("deduction"), deduction)
                self.assertTrue(report["scoring"]["grammar_issues"])
                if deduction is not None:
                    self.assertEqual(grammar["base_points"], 74)

    def test_delivery_critique_cannot_call_slow_flat_speech_natural(self):
        text = ground_delivery_critique(
            "像自然交流而非背稿，语速适中（110词/分），停顿合理，但重音不够突出。",
            {"duration_s": 140.75, "actual_wpm": 110.0, "f0_std_hz": 12.0, "f0_mean_hz": 125.0, "target_minutes": 5.0},
            "自然适中 (约 130–160 词/分)",
            5.0,
        )
        self.assertIn("低于所选", text)
        self.assertIn("更像念稿", text)
        self.assertNotIn("像自然交流而非背稿", text)
        self.assertNotIn("语速适中（110词/分）", text)
        self.assertIn("语速未达目标", text)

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
