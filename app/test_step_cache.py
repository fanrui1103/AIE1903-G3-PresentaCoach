"""Exercise the cloud result cache with mocked model responses."""
import json
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import cloud_clients


class StepCacheTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        directory = Path(stack.enter_context(TemporaryDirectory()))
        self.cache_dir = directory / "steps"
        stack.enter_context(patch.object(cloud_clients, "RESULTS_DIR", directory / "results"))
        self.wav = directory / "test.wav"
        self.wav.write_bytes(b"test audio encoded only for the mock API")
        stack.enter_context(patch.object(cloud_clients, "STEP_CACHE_DIR", self.cache_dir))
        stack.enter_context(patch.object(cloud_clients, "get_api_key", return_value="local-test"))
        self.models = {
            "base_url": "https://example.test/v1",
            "asr": "test-asr",
            "audio_llm": "test-omni",
        }
        stack.enter_context(patch.object(cloud_clients, "get_model_names", return_value=self.models))
        stack.enter_context(patch.object(cloud_clients, "_save_api_log"))
        self.post = stack.enter_context(patch.object(cloud_clients.requests, "post"))

    def set_model_response(self, content):
        response = Mock(ok=True, status_code=200)
        response.json.return_value = {"choices": [{"message": {"content": json.dumps(content)}}]}
        self.post.return_value = response

    def analyze(self, locale="en", duration=3.5):
        transcript = "Hello there, thanks for listening."
        return cloud_clients.step2_analyze_with_audio_llm(
            self.wav, {"duration_s": duration, "speech_s": 2}, transcript, transcript, [],
            "", "", 3.0, "", "", locale=locale,
        )

    def test_step1_reuses_asr_and_check_for_identical_audio(self):
        transcript = "I am we expect we expect to win."
        self.set_model_response({"segments": [{
            "text": transcript, "start_s": 0, "end_s": 3.5,
            "asr_review": {"heard": "I am", "candidate": "Um,", "reason": "Check the opening sound."},
        }]})
        with patch.object(cloud_clients, "_transcribe_audio", return_value=(transcript, [])) as asr:
            first = cloud_clients.step1_transcribe_and_check(self.wav, {"duration_s": 3.5}, "", 3.0, "")
            second = cloud_clients.step1_transcribe_and_check(self.wav, {"duration_s": 3.5}, "", 3.0, "")
        self.assertEqual(first["segments"], second["segments"])
        self.assertEqual([segment["text"] for segment in first["segments"]], [transcript])
        self.assertTrue(first["segments"][0]["repeat"])
        self.assertEqual(first["segments"][0]["asr_review"]["suggestion"], "Um, we expect we expect to win.")
        self.assertTrue(second["cached"])
        asr.assert_called_once()
        self.post.assert_called_once()

    def test_step2_reuses_only_matching_locale_audio_metrics_and_endpoint(self):
        self.set_model_response({
            "rubric_observations": {"grammar": {"level": 1, "strength": "high", "note": "A clear tense error."}},
            "speech_hesitations": [
                {"kind": "repeat", "heard": "I, I am", "tip": "Start after a short pause.", "practice": "I am ready.", "start_s": 1.23},
                {"kind": "filler", "heard": "Um", "start_s": 2},
                {"kind": "repeat", "heard": "We found", "tip": "Slow down.", "practice": "We found a way.", "start_s": 2},
                {"kind": "repeat", "heard": "We, we found", "tip": "Start after a breath.", "practice": "We, we found a way.", "start_s": 2},
                {"kind": "repeat", "heard": "We, we", "tip": "Start after a breath.", "practice": "We found a way.", "start_s": 42},
            ],
        })
        first = self.analyze()
        self.assertNotIn("cached", first)
        cached = self.analyze()
        self.assertTrue(cached["cached"])
        self.assertEqual(first["scores"], cached["scores"])
        self.assertEqual(first["scores"]["grammar_score"], 62)
        self.assertEqual(first["speech_hesitations"], [
            {"heard": "I, I am", "tip": "Start after a short pause.", "practice": "I am ready.", "start_s": 1.2},
            {"heard": "We, we", "tip": "Start after a breath.", "practice": "We found a way.", "start_s": None},
        ])
        self.assertEqual(first["speech_hesitations"], cached["speech_hesitations"])
        self.post.assert_called_once()
        self.assertNotIn("cached", self.analyze(locale="zh-Hant"))
        self.assertNotIn("cached", self.analyze(duration=3.6))
        self.models["base_url"] = "https://other.example.test/v1"
        self.assertNotIn("cached", self.analyze())
        self.assertEqual(self.post.call_count, 4)

    def test_unavailable_cache_does_not_discard_a_completed_report(self):
        self.cache_dir.write_text("the cache directory is unavailable", encoding="utf-8")
        self.set_model_response({"rubric_observations": {"grammar": {"level": 1, "note": "A clear tense error."}}})
        with self.assertLogs(cloud_clients.logger, level="WARNING"):
            report = self.analyze()
        self.assertEqual(report["scores"]["grammar_score"], 52)

    def test_step2_retries_malformed_report_once_and_caches_the_valid_result(self):
        invalid = Mock(ok=True, status_code=200)
        invalid.json.return_value = {"choices": [{"message": {"content": '{"rubric_observations":'}}]}
        self.set_model_response({"rubric_observations": {"grammar": {"level": 2, "note": "Clear sentences."}}})
        self.post.side_effect = [invalid, self.post.return_value]
        with self.assertLogs(cloud_clients.logger, level="WARNING"):
            report = self.analyze()
        self.assertEqual(report["scores"]["grammar_score"], 74)
        self.assertTrue(self.analyze()["cached"])
        self.assertEqual(self.post.call_count, 2)

    def test_step2_stops_after_two_malformed_exports(self):
        self.post.return_value.json.return_value = {"choices": [{"message": {"content": '{"rubric_observations":'}}]}
        with self.assertLogs(cloud_clients.logger, level="WARNING"), self.assertRaises(cloud_clients.ModelOutputError):
            self.analyze()
        self.assertEqual(self.post.call_count, 2)
        self.assertFalse(self.cache_dir.exists())

    def test_step2_recovers_from_one_cloud_connection_failure(self):
        self.set_model_response({"rubric_observations": {"grammar": {"level": 2, "note": "Clear sentences."}}})
        self.post.side_effect = [cloud_clients.requests.ConnectionError("disconnected"), self.post.return_value]
        with self.assertLogs(cloud_clients.logger, level="WARNING"):
            report = self.analyze()
        self.assertEqual(report["scores"]["grammar_score"], 74)
        self.assertEqual(self.post.call_count, 2)

    def test_failed_replace_preserves_previous_entry_and_removes_temp_file(self):
        path = self.cache_dir / "step2.json"
        cloud_clients._step_cache_store(path, {"scores": {"structure_score": 80}})
        first = path.read_bytes()
        with patch.object(Path, "replace", side_effect=PermissionError), self.assertLogs(cloud_clients.logger):
            cloud_clients._step_cache_store(path, {"scores": {"structure_score": 42}})
        self.assertEqual(path.read_bytes(), first)
        self.assertEqual(list(self.cache_dir.iterdir()), [path])


if __name__ == "__main__":
    unittest.main()
