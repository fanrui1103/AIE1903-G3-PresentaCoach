"""Regression checks for quiet speech, transients, and recording quality."""
import io
import json
import unittest

import numpy as np
import soundfile as sf

from acoustic_metrics import analyze_acoustics


class AcousticMetricsTests(unittest.TestCase):
    sample_rate = 16000

    def analyze(self, samples):
        buffer = io.BytesIO()
        sf.write(buffer, samples, self.sample_rate, format="WAV")
        result = analyze_acoustics(buffer.getvalue())
        json.dumps(result, allow_nan=False)
        return result

    def test_silence_and_isolated_click_are_not_speech(self):
        samples = np.zeros(2 * self.sample_rate)
        silence = self.analyze(samples)
        samples[self.sample_rate // 2] = 1.0
        click = self.analyze(samples)
        for result in (silence, click):
            self.assertEqual(result["speech_s"], 0.0)
            self.assertEqual(result["pauses"], [])
            self.assertIsNone(result["spectral"])
        self.assertEqual(silence["clipped_ratio"], 0.0)
        self.assertGreater(click["clipped_ratio"], 0.0)

    def test_quiet_speech_survives_click_and_preserves_a_long_pause(self):
        samples = np.zeros(4 * self.sample_rate)
        t = np.arange(int(0.8 * self.sample_rate)) / self.sample_rate
        tone = 0.006 * np.sin(2 * np.pi * 185 * t)
        samples[8000:8000 + len(tone)] = tone
        samples[42400:42400 + len(tone)] = tone
        samples[3200] = 1.0

        result = self.analyze(samples)

        self.assertAlmostEqual(result["speech_s"], 1.6, delta=0.08)
        self.assertEqual(result["long_pause_count"], 1)
        self.assertAlmostEqual(result["pauses"][0]["duration_s"], 1.35, delta=0.04)
        self.assertAlmostEqual(result["f0_mean_hz"], 185, delta=8)
        self.assertGreater(result["snr_db"], 0)
        self.assertEqual(len(result["spectral"]["mfcc_mean"]), 13)

    def test_boundary_padding_does_not_inflate_measured_speech_ratio(self):
        samples = np.full(self.sample_rate, 0.2)
        result = self.analyze(samples)
        self.assertEqual(result["speech_ratio"], 1.0)
        self.assertEqual(result["pause_s"], 0.0)
        self.assertEqual(result["speech_end_s"], 1.0)
        self.assertIsNone(result["snr_db"])
