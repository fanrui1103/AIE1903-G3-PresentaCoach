"""Regression tests for the audio served by the delivery comparison."""
import io
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import numpy as np
import requests
import soundfile as sf

import server
from acoustic_metrics import delivery_clip_bounds


class DeliveryPlaybackTest(unittest.TestCase):
    def test_step2_serves_the_verified_clip_with_the_whole_sentence(self):
        sample_rate = 16000
        audio = np.zeros(6 * sample_rate)
        audio[sample_rate:4 * sample_rate] = 0.18
        audio[round(4.65 * sample_rate):] = -0.20
        sentence = "First, we built the model."
        demo = "First, / we built the **model**."
        flags = [
            {"phrase": "model", "suggested_break": demo, "start_s": 2, "end_s": 2.4},
            {"phrase": "We tested it.", "suggested_break": "We tested it.", "start_s": 5, "end_s": 6},
            {"phrase": "model", "suggested_break": "We tested it.", "start_s": 2},
            {"phrase": "words absent from the recording", "start_s": 1},
        ]
        segments = [
            {"text": sentence, "start_s": 0.6, "end_s": 3.65},
            {"text": "We tested it.", "start_s": 4.35, "end_s": 6},
        ]

        with TemporaryDirectory() as temp:
            directory = Path(temp)
            sf.write(directory / "test.wav", audio, sample_rate)
            actual_wavs = []

            def recognize(wav):
                actual_wavs.append(wav)
                samples, _ = sf.read(io.BytesIO(wav))
                return sentence if np.max(samples) > 0.1 else "We tested something else."

            with (
                patch.object(server, "RECORDINGS_DIR", directory),
                patch.object(server, "HISTORY_FILE", directory / "history.jsonl"),
                patch.object(server, "analyze_acoustics", return_value={"duration_s": 6, "speech_s": 4}),
                patch.object(server, "step1_transcribe_and_check",
                             side_effect=lambda **options: {"topic": options["topic"], "locale": options["locale"]}),
                patch.object(server, "step2_analyze_with_audio_llm",
                             side_effect=lambda **options: {
                                 "delivery_flags": [dict(flag) for flag in flags],
                                 "pronunciation_flags": [{"word": "absent word"}, {"word": "model"}],
                                 "locale": options["locale"],
                             }),
                patch.object(server, "transcribe_playback_clip", side_effect=recognize),
                patch.object(server, "synthesize_tts_clip", side_effect=lambda text, **options: {
                    "text": text, "voice": options["voice"],
                }),
                server.PresentaCoachServer(("127.0.0.1", 0), server.Handler) as httpd,
            ):
                with self.assertRaises(OSError):
                    server.PresentaCoachServer(httpd.server_address, server.Handler)
                worker = Thread(target=httpd.serve_forever, daemon=True)
                worker.start()
                try:
                    base = f"http://127.0.0.1:{httpd.server_port}"
                    response = requests.post(
                        base + "/api/step1_transcribe",
                        files={"audio": ("试讲.wav", (directory / "test.wav").read_bytes(), "audio/wav")},
                        data={"locale": "zh-Hant", "topic": "演講練習"}, timeout=5,
                    )
                    response.raise_for_status()
                    self.assertEqual(response.json()["asr"], {"locale": "zh-Hant", "topic": "演講練習"})
                    self.assertTrue(response.json()["audio_id"].endswith("试讲.wav"))
                    slides = io.BytesIO()
                    with ZipFile(slides, "w") as deck:
                        deck.writestr(
                            "ppt/slides/slide1.xml",
                            '<slide xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
                            '<a:p><a:t>Small rehearsal</a:t></a:p></slide>',
                        )
                    response = requests.post(
                        base + "/api/parse_pptx", files={"pptx": ("slides.pptx", slides.getvalue())}, timeout=5,
                    )
                    response.raise_for_status()
                    self.assertEqual(response.json()["slide_count"], 1)
                    missing = requests.post(
                        base + "/api/parse_pptx", files={"pptx": (None, "text instead of a file")}, timeout=5,
                    )
                    self.assertEqual(missing.status_code, 400)

                    payload = {
                        "audio_id": "test.wav",
                        "confirmed_transcript": f"{sentence} We tested it.",
                        "segments": segments,
                    }
                    response = requests.post(base + "/api/step2_analyze", json=payload, timeout=5)
                    response.raise_for_status()
                    reference = response.json()["delivery_flags"][0]
                    self.assertFalse(reference["orig_slice_url"])
                    self.assertFalse(reference["orig_clip_verified"])
                    self.assertEqual(reference["tts"]["voice"], "female")
                    self.assertEqual(actual_wavs, [])

                    payload["verify_delivery_audio"] = True
                    payload["tts_voice"] = "male"
                    payload["locale"] = "en"
                    response = requests.post(base + "/api/step2_analyze", json=payload, timeout=5)
                    response.raise_for_status()
                    report = response.json()
                    self.assertEqual(report["locale"], "en")
                    self.assertIn("Measured", report["acoustics"]["pace_verdict"])
                    matched, mismatched, corrected, unknown = report["delivery_flags"]
                    self.assertEqual(len(actual_wavs), 3)
                    self.assertEqual(matched["tts"]["text"], demo)
                    self.assertEqual(matched["tts"]["voice"], "male")
                    self.assertTrue(matched["orig_clip_verified"])
                    self.assertFalse(mismatched["orig_slice_url"])
                    self.assertFalse(mismatched["orig_clip_verified"])
                    self.assertIsNone(mismatched["orig_seek_s"])
                    self.assertFalse(unknown["orig_slice_url"])
                    full_recording = requests.get(base + unknown["orig_audio_url"], timeout=5)
                    full_recording.raise_for_status()
                    self.assertEqual(sf.info(io.BytesIO(full_recording.content)).duration, 6)
                    ranged = requests.get(base + unknown["orig_audio_url"], headers={"Range": "bytes=100-199"}, timeout=5)
                    self.assertEqual(ranged.status_code, 206)
                    self.assertEqual(ranged.headers["Content-Range"], f"bytes 100-199/{len(full_recording.content)}")
                    self.assertEqual(ranged.content, full_recording.content[100:200])
                    invalid_range = requests.get(base + unknown["orig_audio_url"], headers={"Range": "bytes=999999-"}, timeout=5)
                    self.assertEqual(invalid_range.status_code, 416)
                    self.assertEqual(corrected["tts"]["text"], sentence)
                    self.assertEqual(corrected["orig_slice_url"], matched["orig_slice_url"])
                    replay = requests.get(base + matched["orig_slice_url"], timeout=5)
                    replay.raise_for_status()
                    self.assertEqual(replay.content, actual_wavs[0])
                    switched = requests.post(base + "/api/tts", json={"text": demo, "voice": "female"}, timeout=5)
                    switched.raise_for_status()
                    self.assertEqual(switched.json(), {"text": demo, "voice": "female"})
                    samples, rate = sf.read(io.BytesIO(replay.content))
                    self.assertEqual(rate, sample_rate)
                    self.assertAlmostEqual(np.count_nonzero(samples > 0.1) / rate, 3.0)
                    self.assertGreaterEqual(len(samples) - np.flatnonzero(samples > 0.1)[-1], 0.30 * rate)
                    self.assertFalse(np.any(samples < -0.1))
                    missing, approximate = report["pronunciation_flags"]
                    self.assertFalse(missing["orig_slice_url"])
                    self.assertIsNone(missing["orig_seek_s"])
                    self.assertFalse(approximate["orig_slice_url"])
                    self.assertIsNotNone(approximate["orig_seek_s"])

                    payload["segments"] = [{"text": payload["confirmed_transcript"], "start_s": None, "end_s": None}]
                    response = requests.post(base + "/api/step2_analyze", json=payload, timeout=5)
                    response.raise_for_status()
                    self.assertTrue(all(not flag["orig_slice_url"] for flag in response.json()["delivery_flags"]))
                finally:
                    httpd.shutdown()
                    worker.join()

    def test_continuous_speech_is_not_cut_at_an_unverified_boundary(self):
        sample_rate = 16000
        audio = np.full(sample_rate * 6, 0.15)
        self.assertIsNone(delivery_clip_bounds(audio, sample_rate, 2.0, 4.0))


if __name__ == "__main__":
    unittest.main()
