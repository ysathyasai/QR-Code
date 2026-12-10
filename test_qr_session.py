"""App tests with synthetic PNGs, native ZBar, and no clipboard or camera."""

from contextlib import chdir
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image, ImageOps
import zxingcpp
from streamlit.runtime.memory_media_file_storage import MemoryMediaFileStorage
from streamlit.testing.v1 import AppTest

from qr_generator import render_session_qrs
from pyzbar.pyzbar import decode as native_decode
from qr_reader import read_large_qr_code_image, read_multiple_qr_codes, read_qr_image


APP = Path(__file__).with_name("QR-Code.py").resolve()


class SessionImageTests(unittest.TestCase):
    def test_generated_downloads_stay_in_each_session_across_reruns(self):
        with TemporaryDirectory() as directory, chdir(directory):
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
            app = AppTest.from_file(str(APP)).run()
            app.radio(key="main_menu").set_value("Read QR Code").run()
            app.file_uploader[0].set_value([("synthetic.png", png, "image/png")]).run()
            self.assertFalse(app.exception, app.exception)
            self.assertEqual([item.value for item in app.code], ["తెలుగు QR పరీక్ష"])
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_upload_reports_each_image_without_losing_payload_boundaries(self):
        first = "First line\nSecond line"
        last = "తెలుగు second file"
        (png,) = render_session_qrs(first, "High", 10, 4, "black", "white")
        (last_png,) = render_session_qrs(last, "High", 10, 4, "black", "white")
        with BytesIO() as buffer:
            Image.new("RGB", (64, 64), "white").save(buffer, "PNG")
            blank = buffer.getvalue()
        with Image.open(BytesIO(last_png)) as image, BytesIO() as buffer:
            image.convert("RGB").save(buffer, "JPEG", quality=93)
            jpeg = buffer.getvalue()
        with TemporaryDirectory() as directory, chdir(directory):
            app = AppTest.from_file(str(APP)).run()
            app.radio(key="main_menu").set_value("Read QR Code").run()
            app.file_uploader[0].set_value([
                ("repeat.png", png, "image/png"),
                ("broken.png", b"not an image", "image/png"),
                ("repeat.png", blank, "image/png"),
                ("last.jpg", jpeg, "image/jpeg"),
            ]).run()
            self.assertFalse(app.exception, app.exception)
            self.assertEqual([item.value for item in app.text], [
                "1. repeat.png", "2. broken.png", "3. repeat.png", "4. last.jpg",
            ])
            self.assertEqual([item.value for item in app.code], [first, last])
            self.assertIn("Could not read", app.warning[0].value)
            self.assertIn("No readable QR code", app.info[0].value)
            app.file_uploader[0].set_value([("empty.png", blank, "image/png")]).run()
            self.assertFalse(app.code)
            self.assertFalse(app.warning)
            self.assertFalse(any(button.label == "📋 Copy to Clipboard" for button in app.button))
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_upload_offers_exact_utf8_download_without_server_clipboard(self):
        first = "తెలుగు QR\nPreserve the line break"
        second = "https://example.test/a?b=1"
        (one,) = render_session_qrs(first, "High", 10, 4, "black", "white")
        (two,) = render_session_qrs(second, "High", 10, 4, "black", "white")
        with TemporaryDirectory() as directory, chdir(directory):
            app = AppTest.from_file(str(APP)).run()
            app.radio(key="main_menu").set_value("Read QR Code").run()
            original = MemoryMediaFileStorage.load_and_get_id
            with patch.object(MemoryMediaFileStorage, "load_and_get_id", autospec=True,
                              side_effect=original) as stored:
                app.file_uploader[0].set_value([
                    ("one.png", one, "image/png"),
                    ("bad.png", b"not an image", "image/png"),
                    ("two.png", two, "image/png"),
                ]).run()
            self.assertFalse(app.exception, app.exception)
            self.assertEqual([item.value for item in app.code], [first, second])
            self.assertEqual([button.label for button in app.download_button], ["Download decoded text"])
            self.assertFalse(any("clipboard" in button.label.lower() for button in app.button))
            matching = [call.args for call in stored.call_args_list
                        if len(call.args) == 5 and call.args[-1] == "decoded-qr.txt"]
            self.assertEqual(len(matching), 1)
            self.assertEqual(matching[0][1:3], (f"{first}\n{second}".encode("utf-8"), "text/plain"))
            app.file_uploader[0].set_value([("bad.png", b"not an image", "image/png")]).run()
            self.assertFalse(app.download_button)
            self.assertFalse(app.code)
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_ordered_text_fragments_rejoin_without_altering_original_bytes(self):
        original_text = " Intro\n" + "క" * 500 + "\nFinal 🙂 "
        pngs = render_session_qrs(original_text, "High", 7, 4, "black", "white")
        self.assertEqual(len(pngs), 2)
        fragments = [read_qr_image(BytesIO(png)).payloads[0] for png in pngs]
        self.assertEqual("".join(fragments), original_text)
        files = [(f"fragment-{index}.png", png, "image/png") for index, png in enumerate(pngs, 1)]

        def exported_bytes(actions):
            original = MemoryMediaFileStorage.load_and_get_id
            with patch.object(MemoryMediaFileStorage, "load_and_get_id", autospec=True,
                              side_effect=original) as stored:
                actions()
            data = [call.args[1] for call in stored.call_args_list
                    if len(call.args) == 5 and call.args[-1] == "decoded-qr.txt"]
            self.assertEqual(len(data), 1)
            return data[0]

        with TemporaryDirectory() as directory, chdir(directory):
            with patch("qr_reader.read_qr_image", wraps=read_qr_image) as decode_image:
                app = AppTest.from_file(str(APP)).run()
                app.radio(key="main_menu").set_value("Read QR Code").run()
                normal = exported_bytes(lambda: app.file_uploader[0].set_value(files).run())
                self.assertEqual(normal, "\n".join(fragments).encode())
                self.assertEqual(decode_image.call_count, 2)
                self.assertEqual(len(app.checkbox), 1)
                joined = exported_bytes(lambda: app.checkbox(key="join_qr_fragments").check().run())
                self.assertEqual(joined, original_text.encode())
                self.assertEqual(decode_image.call_count, 2)
                swapped = exported_bytes(lambda: app.file_uploader[0].set_value(list(reversed(files))).run())
                self.assertFalse(app.checkbox(key="join_qr_fragments").value)
                self.assertEqual(swapped, "\n".join(reversed(fragments)).encode())
                self.assertEqual(decode_image.call_count, 2)
                app.file_uploader[0].set_value(files + [("bad.png", b"invalid", "image/png")]).run()
                self.assertFalse(app.checkbox)
                self.assertFalse(app.exception)
                self.assertEqual(list(Path(directory).iterdir()), [])

    def test_upload_decoding_reuses_current_results_in_only_one_session(self):
        (one,) = render_session_qrs("First fixture", "High", 10, 4, "black", "white")
        (two,) = render_session_qrs("Second fixture", "High", 10, 4, "black", "white")
        (three,) = render_session_qrs("Changed fixture", "High", 10, 4, "black", "white")
        a = ("repeat.png", one, "image/png")
        b = ("repeat.png", two, "image/png")
        c = ("repeat.png", three, "image/png")
        with TemporaryDirectory() as directory, chdir(directory):
            with patch("qr_reader.read_qr_image", wraps=read_qr_image) as decode_image:
                app = AppTest.from_file(str(APP)).run()
                app.radio(key="main_menu").set_value("Read QR Code").run()
                app.file_uploader[0].set_value([a, b]).run()
                self.assertEqual(decode_image.call_count, 2)
                app.run()
                self.assertEqual(decode_image.call_count, 2)
                self.assertEqual([item.value for item in app.code], ["First fixture", "Second fixture"])
                app.file_uploader[0].set_value([b, a]).run()
                self.assertEqual(decode_image.call_count, 2)
                self.assertEqual([item.value for item in app.code], ["Second fixture", "First fixture"])
                app.file_uploader[0].set_value([b, c]).run()
                self.assertEqual(decode_image.call_count, 3)
                self.assertEqual([item.value for item in app.code], ["Second fixture", "Changed fixture"])
                self.assertEqual(len(app.session_state["qr_uploaded_results"]), 2)
                app.file_uploader[0].set_value([]).run()
                self.assertNotIn("qr_uploaded_results", app.session_state)
                self.assertFalse(app.code)
                app.file_uploader[0].set_value([b, b]).run()
                self.assertEqual(decode_image.call_count, 4)
                self.assertEqual([item.value for item in app.code], ["Second fixture", "Second fixture"])
                other = AppTest.from_file(str(APP)).run()
                other.radio(key="main_menu").set_value("Read QR Code").run()
                other.file_uploader[0].set_value([b]).run()
                self.assertEqual(decode_image.call_count, 5)
                app.radio(key="main_menu").set_value("Generate QR Code").run()
                self.assertNotIn("qr_uploaded_results", app.session_state)
                self.assertEqual([item.value for item in other.code], ["Second fixture"])
                self.assertFalse(app.exception or other.exception)
                self.assertEqual(list(Path(directory).iterdir()), [])

    def test_camera_photo_reuses_the_reader_and_clearing_removes_the_result(self):
        payload = "తెలుగు camera fixture"
        (png,) = render_session_qrs(payload, "High", 10, 4, "black", "white")
        with Image.open(BytesIO(png)) as image, BytesIO() as encoded:
            image.convert("RGB").save(encoded, "JPEG", quality=92)
            jpeg = encoded.getvalue()
        with TemporaryDirectory() as directory, chdir(directory):
            with patch("streamlit.camera_input", return_value=None) as capture:
                app = AppTest.from_file(str(APP)).run()
                app.radio(key="main_menu").set_value("Scan QR Code").run()
                capture.assert_called_once()
                self.assertFalse(app.code)
                capture.return_value = BytesIO(jpeg)
                app.run()
                self.assertFalse(app.exception, app.exception)
                self.assertEqual([item.value for item in app.code], [payload])
                capture.return_value = BytesIO(b"not a photo")
                app.run()
                self.assertFalse(app.code)
                self.assertIn("No readable QR code", app.warning[0].value)
                capture.return_value = None
                app.run()
                self.assertFalse(app.code)
                self.assertFalse(app.warning)
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_native_reader_ignores_code128_next_to_a_qr(self):
        payload = "https://example.test/one-qr"
        (png,) = render_session_qrs(payload, "High", 8, 4, "black", "white")
        code128 = zxingcpp.create_barcode("synthetic-retail-label-123", zxingcpp.BarcodeFormat.Code128)
        linear = Image.fromarray(zxingcpp.write_barcode_to_image(code128, scale=3)).convert("RGB")
        with Image.open(BytesIO(png)) as qr, BytesIO() as mixed, BytesIO() as barcode_only:
            canvas = Image.new("RGB", (max(qr.width, linear.width) + 40, qr.height + linear.height + 60), "white")
            canvas.paste(qr.convert("RGB"), (20, 20))
            canvas.paste(linear, (20, qr.height + 40))
            canvas.save(mixed, "PNG")
            linear.save(barcode_only, "PNG")

            self.assertEqual(read_multiple_qr_codes([BytesIO(mixed.getvalue())]), payload)
            self.assertEqual(read_multiple_qr_codes([BytesIO(barcode_only.getvalue())]), "")
            self.assertEqual(read_multiple_qr_codes([BytesIO(b"invalid"), BytesIO(png)]), payload)
            with TemporaryDirectory() as directory:
                path = Path(directory) / "mixed.png"
                path.write_bytes(mixed.getvalue())
                self.assertEqual(read_large_qr_code_image(path), payload)

    def test_light_on_dark_qr_retries_without_repeating_successful_decodes(self):
        payload = "తెలుగు light modules"
        (normal,) = render_session_qrs(payload, "High", 9, 4, "black", "white")
        (inverted,) = render_session_qrs(payload, "High", 9, 4, "white", "black")
        with patch("qr_reader.decode", wraps=native_decode) as detector:
            self.assertEqual(read_qr_image(BytesIO(normal)).payloads, (payload,))
            self.assertEqual(detector.call_count, 1)
            detector.reset_mock()
            self.assertEqual(read_qr_image(BytesIO(inverted)).payloads, (payload,))
            self.assertEqual(detector.call_count, 2)
            detector.reset_mock()
            with Image.new("L", (150, 150), 0) as blank, BytesIO() as encoded:
                blank.save(encoded, "PNG")
                self.assertEqual(read_qr_image(encoded).payloads, ())
            self.assertEqual(detector.call_count, 1)
        with Image.open(BytesIO(inverted)) as image, BytesIO() as encoded:
            image.convert("RGB").save(encoded, "JPEG", quality=92)
            jpeg = encoded.getvalue()
        with TemporaryDirectory() as directory, chdir(directory):
            with patch("streamlit.camera_input", return_value=BytesIO(jpeg)):
                app = AppTest.from_file(str(APP)).run()
                app.radio(key="main_menu").set_value("Scan QR Code").run()
                self.assertFalse(app.exception)
                self.assertEqual([item.value for item in app.code], [payload])
                self.assertEqual(list(Path(directory).iterdir()), [])

    def test_transparent_png_decodes_like_its_white_background_preview(self):
        payload = "తెలుగు QR on a transparent layer"
        (png,) = render_session_qrs(payload, "High", 8, 4, "black", "white")
        with Image.open(BytesIO(png)) as qr:
            mask = ImageOps.invert(qr.convert("L"))
            with Image.new("RGBA", qr.size, (0, 0, 0, 0)) as rgba, BytesIO() as rgba_file:
                rgba.putalpha(mask)
                rgba.save(rgba_file, "PNG")
                rgba_png = rgba_file.getvalue()
            with mask.point(lambda value: int(value != 0)).convert("P") as indexed, BytesIO() as palette_file:
                indexed.putpalette([0, 0, 0] * 256)
                indexed.save(palette_file, "PNG", transparency=0)
                palette_png = palette_file.getvalue()
        for name, data in (("alpha.png", rgba_png), ("indexed.png", palette_png)):
            with self.subTest(name=name):
                self.assertEqual(read_qr_image(BytesIO(data)).payloads, (payload,))
        with TemporaryDirectory() as directory, chdir(directory):
            path = Path(directory) / "tiled.png"
            path.write_bytes(rgba_png)
            self.assertEqual(read_large_qr_code_image(path), payload)
            path.unlink()
            app = AppTest.from_file(str(APP)).run()
            app.radio(key="main_menu").set_value("Read QR Code").run()
            app.file_uploader[0].set_value([
                ("alpha.png", rgba_png, "image/png"),
                ("indexed.png", palette_png, "image/png"),
            ]).run()
            self.assertFalse(app.exception)
            self.assertEqual([item.value for item in app.code], [payload, payload])
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_large_image_reads_qr_codes_that_cross_tiles_once_each(self):
        placements = (
            ("Same content", (1000, 290)),
            ("Same content", (310, 1000)),
            ("Crosses both", (1000, 1000)),
            ("Inside tile", (1400, 1400)),
        )
        with TemporaryDirectory() as directory:
            path = Path(directory) / "tiled.png"
            with Image.new("RGB", (1650, 1650), "white") as canvas:
                for label, (x, y) in placements:
                    (png,) = render_session_qrs(label, "High", 8, 4, "black", "white")
                    with Image.open(BytesIO(png)) as qr:
                        canvas.paste(qr, (x - qr.width // 2, y - qr.height // 2))
                canvas.save(path, "PNG")
            self.assertCountEqual(read_large_qr_code_image(path).splitlines(),
                                  [label for label, _ in placements])

    def test_one_image_can_return_multiple_distinct_qr_payloads(self):
        expected = ("First\nQR", "Second QR")
        pngs = [render_session_qrs(value, "High", 8, 4, "black", "white")[0]
                for value in expected]
        with Image.open(BytesIO(pngs[0])) as left, Image.open(BytesIO(pngs[1])) as right:
            with Image.new("RGB", (left.width + right.width + 32, max(left.height, right.height)), "white") as canvas:
                canvas.paste(left, (0, 0))
                canvas.paste(right, (left.width + 32, 0))
                with BytesIO() as encoded:
                    canvas.save(encoded, "PNG")
                    result = read_qr_image(encoded)
        self.assertTrue(result.readable)
        # ZBar's symbol ordering is not contractual; the payload boundaries are.
        self.assertCountEqual(result.payloads, expected)
        self.assertFalse(read_qr_image(BytesIO(b"invalid")).readable)

    def test_url_form_never_leaves_a_stale_or_partial_download(self):
        with TemporaryDirectory() as directory, chdir(directory):
            app = AppTest.from_file(str(APP)).run()
            next(x for x in app.selectbox if x.label == "Select Data Type").select("URL").run()
            next(x for x in app.selectbox if x.label == "Error Correction Level").select("High").run()
            app.text_area(key="qr_data").set_value("https://example.test/one")
            next(x for x in app.button if x.label == "Generate").click().run()
            self.assertEqual(len(app.download_button), 1)
            app.text_area(key="qr_data").set_value("https://example.test/search?q=" + "a" * 1400)
            next(x for x in app.button if x.label == "Generate").click().run()
            self.assertFalse(app.exception)
            self.assertIn("too long for one QR code", app.error[0].value)
            self.assertFalse(app.download_button)
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_equal_brightness_error_clears_previous_qr_download(self):
        with TemporaryDirectory() as directory, chdir(directory):
            app = AppTest.from_file(str(APP)).run()
            app.text_area(key="qr_data").set_value("Synthetic fixture")
            next(button for button in app.button if button.label == "Generate").click().run()
            self.assertEqual(len(app.download_button), 1)
            app.color_picker[0].set_value("#ff0000").run()
            app.color_picker[1].set_value("#008200").run()
            next(button for button in app.button if button.label == "Generate").click().run()
            self.assertFalse(app.exception)
            self.assertTrue(any("same brightness" in message.value for message in app.error))
            self.assertFalse(app.download_button)
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_batch_form_clears_older_downloads_after_line_overflow(self):
        with TemporaryDirectory() as directory, chdir(directory):
            app = AppTest.from_file(str(APP)).run()
            next(x for x in app.selectbox if x.label == "Select Data Type").select("Batch").run()
            next(x for x in app.selectbox if x.label == "Error Correction Level").select("High").run()
            app.text_area(key="qr_data").set_value("First item\n\nSecond item")
            next(x for x in app.button if x.label == "Generate").click().run()
            self.assertEqual(len(app.download_button), 2)
            app.text_area(key="qr_data").set_value("First item\n\n" + "a" * 1400)
            next(x for x in app.button if x.label == "Generate").click().run()
            self.assertFalse(app.exception)
            self.assertIn("Line 3", app.error[0].value)
            self.assertFalse(app.download_button)
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_zip_prepares_lazily_and_is_invalidated_by_new_submission(self):
        with TemporaryDirectory() as directory, chdir(directory):
            app = AppTest.from_file(str(APP)).run()
            next(x for x in app.selectbox if x.label == "Select Data Type").select("Batch").run()
            app.text_area(key="qr_data").set_value("First item\nSecond item")
            next(x for x in app.button if x.label == "Generate").click().run()
            self.assertNotIn("prepared_qr_zip", app.session_state)
            self.assertEqual(len(app.download_button), 2)
            next(x for x in app.button if x.label.startswith("Prepare ZIP")).click().run()
            self.assertEqual(len(app.download_button), 3)
            self.assertTrue(all(button.proto.ignore_rerun for button in app.download_button))
            prepared = app.session_state["prepared_qr_zip"]
            app.run()
            self.assertEqual(app.session_state["prepared_qr_zip"], prepared)

            app.text_area(key="qr_data").set_value("   ")
            next(x for x in app.button if x.label == "Generate").click().run()
            self.assertFalse(app.download_button)
            self.assertNotIn("prepared_qr_zip", app.session_state)
            app.text_area(key="qr_data").set_value("New single item")
            next(x for x in app.button if x.label == "Generate").click().run()
            self.assertEqual(len(app.download_button), 1)
            self.assertNotIn("prepared_qr_zip", app.session_state)
            self.assertFalse(any(x.label.startswith("Prepare ZIP") for x in app.button))
            self.assertEqual(list(Path(directory).iterdir()), [])
            self.assertFalse(app.exception)
