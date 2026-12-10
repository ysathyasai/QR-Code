"""Local app tests with synthetic PNGs, native ZBar, and no clipboard or camera."""

from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType
import sys
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from qr_generator import render_session_qrs


APP = Path(__file__).with_name("QR-Code.py").resolve()


class SessionImageTests(unittest.TestCase):
    def test_generated_downloads_stay_in_each_session_across_reruns(self):
        with TemporaryDirectory() as directory, chdir(directory):
            with patch.dict(sys.modules, {"pyperclip": ModuleType("pyperclip")}):
                first = AppTest.from_file(str(APP)).run()
                first.text_area(key="qr_data").set_value("Synthetic first session")
                next(button for button in first.button if button.label == "Generate").click().run()
                self.assertFalse(first.exception)
                self.assertEqual(len(first.download_button), 1)
                prepared = first.session_state["prepared_qr_pngs"]
                first.run()
                self.assertEqual(first.session_state["prepared_qr_pngs"], prepared)
                self.assertEqual(len(first.download_button), 1)

                second = AppTest.from_file(str(APP)).run()
                self.assertFalse(second.download_button)
                second.text_area(key="qr_data").set_value("Synthetic second session")
                next(button for button in second.button if button.label == "Generate").click().run()
                self.assertFalse(second.exception)
                self.assertNotEqual(second.session_state["prepared_qr_pngs"], prepared)
                self.assertEqual(first.session_state["prepared_qr_pngs"], prepared)
                self.assertEqual(list(Path(directory).iterdir()), [])

    def test_upload_decodes_without_creating_a_saved_file(self):
        (png,) = render_session_qrs("తెలుగు QR పరీక్ష", "High", 10, 4, "black", "white")
        with TemporaryDirectory() as directory, chdir(directory):
            with patch.dict(sys.modules, {"pyperclip": ModuleType("pyperclip")}):
                app = AppTest.from_file(str(APP)).run()
                app.radio(key="main_menu").set_value("Read QR Code").run()
                app.file_uploader[0].set_value([("synthetic.png", png, "image/png")]).run()
                self.assertFalse(app.exception, app.exception)
                decoded = next(area.value for area in app.text_area if area.label == "Decoded Data")
                self.assertIn("తెలుగు QR పరీక్ష", decoded)
                self.assertEqual(list(Path(directory).iterdir()), [])
