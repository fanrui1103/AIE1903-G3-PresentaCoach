"""Smoke tests: bad clicks and junk input must get an error page, not a dead connection."""
from threading import Thread
import unittest

import requests

import server


class SmokeTests(unittest.TestCase):
    def setUp(self):
        self.httpd = server.PresentaCoachServer(("127.0.0.1", 0), server.Handler)
        self.worker = Thread(target=self.httpd.serve_forever, daemon=True)
        self.worker.start()
        self.addCleanup(self._stop)
        self.base = f"http://127.0.0.1:{self.httpd.server_port}"

    def _stop(self):
        self.httpd.shutdown()
        self.worker.join(timeout=2)
        self.httpd.server_close()

    def test_home_and_static_pages_open(self):
        page = requests.get(self.base + "/PR3COACH.com/", timeout=5)
        self.assertEqual(page.status_code, 200)
        self.assertIn("开始我的练习", page.text)
        self.assertIn("step1Btn", page.text)
        script = requests.get(self.base + "/static/i18n.js", timeout=5)
        self.assertEqual(script.status_code, 200)
        missing = requests.get(self.base + "/static/missing.js", timeout=5)
        self.assertEqual(missing.status_code, 404)
        escaped = requests.get(self.base + "/static/../server.py", timeout=5)
        self.assertEqual(escaped.status_code, 404)
        missing_slice = requests.get(self.base + "/slice-audio?file=missing.wav&start=nope", timeout=5)
        self.assertEqual(missing_slice.status_code, 404)
        bad_slice = requests.get(self.base + "/slice-audio?file=__midterm_eng__&start=nope&end=1", timeout=5)
        self.assertIn(bad_slice.status_code, (200, 400, 404))
        if bad_slice.status_code != 404:
            self.assertEqual(bad_slice.status_code, 400)

    def test_bad_step1_input_returns_400_instead_of_dropping_the_connection(self):
        bad_minutes = requests.post(
            self.base + "/api/step1_transcribe",
            data={"target_minutes": "abc", "sample_key": "eng_demo"},
            files={"marker": (None, "1")},
            timeout=5,
        )
        self.assertEqual(bad_minutes.status_code, 400)
        self.assertIn("target_minutes", bad_minutes.json()["error"])

        missing_audio = requests.post(self.base + "/api/step1_transcribe", data={"target_minutes": "3"}, timeout=5)
        self.assertEqual(missing_audio.status_code, 400)

        empty_slides = requests.post(
            self.base + "/api/parse_pptx",
            files={"pptx": ("empty.pptx", b"", "application/vnd.openxmlformats-officedocument.presentationml.presentation")},
            timeout=5,
        )
        self.assertEqual(empty_slides.status_code, 400)

    def test_bad_step2_input_returns_an_error_code(self):
        broken = requests.post(
            self.base + "/api/step2_analyze",
            data=b"{not json",
            headers={"Content-Type": "application/json"},
            timeout=5,
        )
        self.assertEqual(broken.status_code, 400)

        missing = requests.post(
            self.base + "/api/step2_analyze",
            json={"audio_id": "does-not-exist", "target_minutes": "nope", "confirmed_transcript": "Hello"},
            timeout=5,
        )
        self.assertEqual(missing.status_code, 404)

        bad_minutes = requests.post(
            self.base + "/api/step2_analyze",
            json={"audio_id": "__midterm_eng__", "target_minutes": "nope", "segments": "not-a-list"},
            timeout=8,
        )
        self.assertEqual(bad_minutes.status_code, 400)
        self.assertIn("target_minutes", bad_minutes.json()["error"])
