"""Red flags locked from words the user changed after transcription."""
import unittest

from cloud_clients import forced_pronunciation_flags, merge_pronunciation_flags


CONFIRMED = "First we use a large model. It starts messy, then it improves. We do not miss the point."


class CorrectionFlagTests(unittest.TestCase):
    def test_asr_correction_is_not_pronunciation_evidence(self):
        flags = forced_pronunciation_flags(
            [{"from": "There was ready for the talk.", "to": "They was ready for the talk.", "kind": "asr"}],
            "They was ready for the talk.",
        )
        self.assertEqual(flags, [])

    def test_replaced_word_is_locked_even_if_the_model_omits_it(self):
        forced = forced_pronunciation_flags(
            [{
                "from": "First we use a very big mold.",
                "to": "First we use a large model.",
            }],
            CONFIRMED,
        )
        self.assertEqual([item["word"] for item in forced], ["large model"])
        self.assertEqual(forced[0]["heard"], "very big mold")
        self.assertEqual(forced[0]["source"], "user_correction")
        self.assertIn("mold", forced[0]["issue"])

        merged = merge_pronunciation_flags(
            [{"word": "large model", "issue": "model opinion"}, {"word": "point", "issue": "extra"}],
            forced,
        )
        self.assertEqual(merged[0]["source"], "user_correction")
        self.assertEqual(merged[1]["word"], "point")
        self.assertNotIn("model opinion", merged[0]["issue"])

    def test_repeats_fillers_and_inflection_do_not_become_red(self):
        flags = forced_pronunciation_flags(
            [
                {"from": "Then we compare compare results.", "to": "Then we compare results."},
                {"from": "Uh, first we begin.", "to": "First we begin."},
                {"from": "Then it improve.", "to": "Then it improves."},
            ],
            "Then we compare results. First we begin. Then it improves.",
        )
        self.assertEqual(flags, [])

    def test_two_heard_words_can_map_to_one_intended_word(self):
        flags = forced_pronunciation_flags(
            [{"from": "We miss us the deadline.", "to": "We misses the deadline."}],
            "We misses the deadline.",
        )
        self.assertEqual(len(flags), 1)
        self.assertEqual(flags[0]["heard"], "miss us")
        self.assertEqual(flags[0]["word"], "misses")

    def test_a_rewrite_longer_than_three_words_is_not_painted_red(self):
        flags = forced_pronunciation_flags(
            [{
                "from": "Alpha beta gamma delta epsilon.",
                "to": "First we use a large model.",
            }],
            CONFIRMED,
        )
        self.assertEqual(flags, [])

    def test_english_note_states_the_limit(self):
        flags = forced_pronunciation_flags(
            [{"from": "a mold", "to": "a model"}],
            CONFIRMED,
            locale="en",
        )
        self.assertEqual(flags[0]["word"], "model")
        self.assertIn("not a phoneme score", flags[0]["issue"])


if __name__ == "__main__":
    unittest.main()
