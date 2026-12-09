import unittest
from pathlib import Path

from cloud_clients import _explanation_language


APP_DIR = Path(__file__).resolve().parent
STATIC_DIR = APP_DIR / "static"


class FrontendI18nTests(unittest.TestCase):
    def test_language_selector_and_assets_are_linked(self):
        html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
        self.assertIn("<title>PR3COACH", html)
        self.assertIn("PR3COACH · 声演教练", html)
        self.assertIn('id="language-select"', html)
        self.assertIn('/static/i18n.js', html)
        self.assertIn('/static/theme.css', html)
        for locale in ("zh-Hans", "zh-Hant", "en"):
            self.assertIn(f'value="{locale}"', html)

    def test_i18n_dictionary_contains_all_locales(self):
        script = (STATIC_DIR / "i18n.js").read_text(encoding="utf-8")
        for locale in ("zh-Hans", "zh-Hant", "en"):
            self.assertIn(f'"{locale}"', script)
        self.assertIn("MutationObserver", script)

    def test_api_payloads_include_locale(self):
        html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
        self.assertGreaterEqual(html.count('locale: document.documentElement.lang'), 1)
        self.assertIn('form.append("locale"', html)

    def test_backend_accepts_locale(self):
        server = (APP_DIR / "server.py").read_text(encoding="utf-8")
        self.assertIn('form.getfirst("locale")', server)
        self.assertIn('req.get("locale")', server)
        self.assertIn("locale=locale", server)
        self.assertIn('path.startswith("/static/")', server)
        self.assertIn('"/PR3COACH.com/"', server)

    def test_team_upload_and_voice_controls_are_preserved(self):
        html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
        for element_id in (
            "pptxDropZone",
            "dropZone",
            "clearPptxBtn",
            "clearFileBtn",
            "ttsVoice",
            "reportVoice",
        ):
            self.assertIn(f'id="{element_id}"', html)

    def test_home_view_and_pointer_interaction_are_present(self):
        html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
        theme = (STATIC_DIR / "theme.css").read_text(encoding="utf-8")
        self.assertIn('id="homeView"', html)
        self.assertIn('id="workspaceView" class="workspace-view hidden"', html)
        self.assertIn('id="startPracticeBtn"', html)
        self.assertIn('id="pointerScene"', html)
        self.assertIn("pointermove", html)
        self.assertIn("--pointer-x", html)
        self.assertNotIn("移动鼠标，和声音互动", html)
        self.assertNotIn("光标会改变声场、光晕与波形", html)
        self.assertIn("--wave-boost", theme)
        self.assertIn(".home-features", theme)

    def test_audio_processing_progress_overlay_is_wired(self):
        html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
        theme = (STATIC_DIR / "theme.css").read_text(encoding="utf-8")
        self.assertIn('id="processingOverlay"', html)
        self.assertIn('id="processingBar"', html)
        self.assertIn('aria-valuemin="0"', html)
        self.assertIn('aria-valuemax="100"', html)
        self.assertIn("beginProcessing({", html)
        self.assertIn("postFormWithProgress(", html)
        self.assertIn('<dialog id="processingOverlay"', html)
        self.assertIn("processingOverlay.showModal()", html)
        self.assertIn('xhr.upload.addEventListener("load", onUploaded)', html)
        self.assertIn("finishProcessing(", html)
        self.assertIn(".processing-overlay", theme)
        self.assertIn(".processing-stages", theme)

    def test_cloud_explanation_languages(self):
        self.assertEqual(_explanation_language("zh-Hans"), "Simplified Chinese")
        self.assertEqual(_explanation_language("zh-Hant"), "Traditional Chinese")
        self.assertEqual(_explanation_language("en"), "English")


if __name__ == "__main__":
    unittest.main()
