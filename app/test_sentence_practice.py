"""Integration test for the one-sentence practice endpoint."""
import io
from threading import Thread
import unittest
from unittest.mock import patch

import numpy as np
import requests
import soundfile as sf

import server


class SentencePracticeEndpointTests(unittest.TestCase):
    def test_practice_endpoint_returns_quality_and_offline_status(self):
        sr = 16000
        audio = 0.15 * np.sin(2 * np.pi * 180 * np.arange(sr) / sr).astype(np.float32)
        wav_buffer = io.BytesIO()
        sf.write(wav_buffer, audio, sr, format="WAV")

        with (
            patch.object(server, "get_api_key", return_value=""),
            patch.object(server, "synthesize_tts_clip", return_value={"ok": False}),
            server.PresentaCoachServer(("127.0.0.1", 0), server.Handler) as httpd,
        ):
            worker = Thread(target=httpd.serve_forever, daemon=True)
            worker.start()
            try:
                response = requests.post(
                    f"http://127.0.0.1:{httpd.server_port}/api/practice_sentence",
                    files={"audio": ("sentence.wav", wav_buffer.getvalue(), "audio/wav")},
                    data={
                        "target_text": "This is the revised sentence.",
                        "original_text": "This is the original sentence.",
                        "original_clip_url": "/slice-audio?file=test.wav&start=1&end=3",
                    },
                    timeout=5,
                )
                response.raise_for_status()
                payload = response.json()
                self.assertTrue(payload["ok"])
                self.assertEqual(payload["mode"], "offline_demo_no_asr")
                self.assertIsNone(payload["score"])
                self.assertGreater(payload["audio_quality"]["score"], 0)
                self.assertEqual(
                    payload["original_clip_url"],
                    "/slice-audio?file=test.wav&start=1&end=3",
                )
            finally:
                httpd.shutdown()
                worker.join()


if __name__ == "__main__":
    unittest.main()
