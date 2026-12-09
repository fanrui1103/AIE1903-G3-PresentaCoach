import unittest

from pronunciation_watch import pronunciation_watch


class PronunciationWatchTests(unittest.TestCase):
    def test_everyday_words_stay_out_and_hard_words_stay_in(self):
        items = pronunciation_watch(
            "Morning. Today I talk. I was too lazy. I just kept putting it off. "
            "Laziness is usually not the problem. The task is vague and messy. "
            "Procrastination feels uncomfortable when a specific action feels manageable."
        )
        by_word = {item["word"].casefold(): item for item in items}
        for familiar in (
            "morning", "today", "talk", "was", "lazy", "kept", "putting", "laziness",
            "usually", "problem", "task", "vague", "messy", "feels", "specific", "action",
        ):
            self.assertNotIn(familiar, by_word)
        self.assertIn("procrastination", by_word)
        self.assertIn("uncomfortable", by_word)
        self.assertIn("manageable", by_word)
        self.assertTrue(by_word["procrastination"]["ipa"])
        self.assertEqual(by_word["procrastination"]["source"], "cmu")
