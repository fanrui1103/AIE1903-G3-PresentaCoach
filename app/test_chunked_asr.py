"""Tests for chunked ASR transcription of long audio."""
import base64
import io
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
import soundfile as sf

import cloud_clients


class ChunkedAsrTests(unittest.TestCase):
    def test_exact_boundary_duration_uses_wave_length_and_deduplicates_overlap(self):
        sample_rate = 16000
        durations = []
        replies = iter([("The model is ready.", []), ("Is ready. Next, we test it.", [])])

        def fake_transcribe(encoded, *_):
            durations.append(sf.info(io.BytesIO(base64.b64decode(encoded))).duration)
            return next(replies)

        with TemporaryDirectory() as folder:
            wav = Path(folder) / "boundary.wav"
            sf.write(wav, np.zeros(sample_rate + 64), sample_rate)
            with patch.object(cloud_clients, "_transcribe_audio", side_effect=fake_transcribe):
                text, _ = cloud_clients._transcribe_audio_chunked(
                    wav, "model", "url", {}, duration_s=1.0, max_chunk_s=1.0, overlap_s=0.1,
                )
        self.assertEqual(durations, [1.0, 0.104])
        self.assertEqual(text, "The model is ready. Next, we test it.")

    def test_pause_cut_keeps_spoken_repetition_and_tracks_chunk_time(self):
        sample_rate = 16000
        replies = [("Remember good design.", [{"detail": "first chunk"}]), ("Good design works.", [])]
        with TemporaryDirectory() as folder:
            wav = Path(folder) / "paused.wav"
            sf.write(wav, np.zeros(int(sample_rate * 1.8)), sample_rate)
            with patch.object(cloud_clients, "_transcribe_audio", side_effect=replies) as asr:
                text, info = cloud_clients._transcribe_audio_chunked(
                    wav, "model", "url", {}, duration_s=1.8, max_chunk_s=1.0, overlap_s=0.1,
                    pauses=[{"start_s": 0.8, "end_s": 1.0}],
                )
        self.assertEqual(asr.call_count, 2)
        self.assertEqual(text, "Remember good design. Good design works.")
        self.assertEqual(info[0]["end_s"], 0.9)

    def test_long_audio_is_split_and_merged(self):
        sample_rate = 16000
        audio = (0.1 * np.sin(2 * np.pi * 220 * np.arange(sample_rate * 3) / sample_rate)).astype(np.float32)
        with TemporaryDirectory() as td:
            wav = Path(td) / "long.wav"
            sf.write(wav, audio, sample_rate)

            def fake_transcribe(audio_b64, *args, **kwargs):
                fake_transcribe.calls += 1
                return f"chunk {fake_transcribe.calls}", []
            fake_transcribe.calls = 0

            with patch.object(cloud_clients, "_transcribe_audio", side_effect=fake_transcribe):
                text, _ = cloud_clients._transcribe_audio_chunked(
                    wav, "model", "url", {}, duration_s=3.0, max_chunk_s=1.0, overlap_s=0.1
                )
            self.assertGreaterEqual(fake_transcribe.calls, 3)
            self.assertEqual(text, " ".join(f"chunk {i}" for i in range(1, fake_transcribe.calls + 1)))

    def test_short_audio_uses_single_call(self):
        sample_rate = 16000
        audio = np.zeros(sample_rate, dtype=np.float32)
        with TemporaryDirectory() as td:
            wav = Path(td) / "short.wav"
            sf.write(wav, audio, sample_rate)
            with patch.object(cloud_clients, "_transcribe_audio", return_value=("hi", [])) as mock:
                text, _ = cloud_clients._transcribe_audio_chunked(wav, "m", "u", {}, duration_s=1.0, max_chunk_s=60.0)
            self.assertEqual(mock.call_count, 1)
            self.assertEqual(text, "hi")


if __name__ == "__main__":
    unittest.main()
