"""Exercise single-sentence practice over the local HTTP endpoint."""
import io
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch

import numpy as np
import requests
import soundfile as sf

import server


class SentenceRetryTest(unittest.TestCase):
    def test_retry_scores_whole_words_and_keeps_audio_out_of_recordings(self):
        rate = 16000
        tone = 0.1 * np.sin(2 * np.pi * 185 * np.arange(rate) / rate)

        def make_wav(samples):
            buf = io.BytesIO()
            sf.write(buf, samples, rate, format="WAV")
            return buf.getvalue()

        with (
            TemporaryDirectory() as folder,
            patch.object(server, "get_api_key", return_value="test-key") as key,
            patch.object(server, "transcribe_playback_clip", return_value="The models work today.") as asr,
            server.PresentaCoachServer(("127.0.0.1", 0), server.Handler) as http,
        ):
            recordings = Path(folder)
            worker = Thread(target=http.serve_forever, daemon=True)
            worker.start()
            url = f"http://127.0.0.1:{http.server_port}/api/retry_sentence"
            try:
                with patch.object(server, "RECORDINGS_DIR", recordings):
                    def submit(content, target="The **model** / works today."):
                        return requests.post(
                            url, data={"target": target},
                            files={"audio": ("sentence.wav", content, "audio/wav")}, timeout=20,
                        )

                    response = submit(make_wav(tone))
                    response.raise_for_status()
                    self.assertEqual(response.json()["similarity"], 0.5)
                    self.assertEqual(response.json()["target_word_count"], 4)
                    self.assertEqual(response.json()["heard_word_count"], 4)
                    asr.assert_called_once()
                    sent_audio = sf.info(io.BytesIO(asr.call_args.args[0]))
                    self.assertEqual((sent_audio.samplerate, sent_audio.channels), (rate, 1))

                    silence = submit(make_wav(np.zeros(rate)))
                    silence.raise_for_status()
                    self.assertIsNone(silence.json()["similarity"])
                    self.assertEqual(silence.json()["heard_word_count"], 0)
                    self.assertEqual(submit(b"invalid audio").status_code, 400)
                    self.assertEqual(submit(make_wav(tone), target="***").status_code, 400)
                    key.return_value = ""
                    self.assertEqual(submit(make_wav(tone)).status_code, 503)
                    asr.assert_called_once()
                    self.assertEqual(list(recordings.iterdir()), [])
            finally:
                http.shutdown()
                worker.join()
