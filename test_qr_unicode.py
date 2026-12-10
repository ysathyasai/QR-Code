"""Offline round-trips through an independent QR decoder."""

from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from PIL import Image, ImageChops
import zxingcpp

from qr_generator import generate_qr_codes, pack_qr_pngs, render_batch_qrs, render_session_qrs, split_text


class UnicodeQRTests(unittest.TestCase):
    def assert_roundtrip(self, payload, correction, count):
        with TemporaryDirectory() as directory:
            outputs = generate_qr_codes(payload, str(Path(directory) / "synthetic"), correction, 7, 4, "#000000", "#ffffff")
            self.assertEqual(len(outputs), count)
            decoded = []
            for path in outputs:
                with Image.open(path) as image:
                    self.assertEqual(image.format, "PNG")
                    result = zxingcpp.read_barcode(image)
                    self.assertIsNotNone(result)
                    self.assertLessEqual(len(result.bytes), 1273)
                    # Every independent QR symbol must decode as valid UTF-8 by itself.
                    decoded.append(result.bytes.decode("utf-8"))
        self.assertEqual("".join(decoded), payload)

    def test_large_telugu_payload_at_high_correction(self):
        self.assert_roundtrip("క" * 500, "High", 2)

    def test_synthetic_url_and_short_telugu_roundtrip(self):
        self.assert_roundtrip("https://example.test/qr?source=demo", "High", 1)
        self.assert_roundtrip("తెలుగు QR పరీక్ష", "High", 1)

    def test_in_memory_session_output_decodes_and_has_a_size_limit(self):
        payload = "తెలుగు QR పరీక్ష"
        (png,) = render_session_qrs(payload, "High", 10, 4, "black", "white")
        with Image.open(BytesIO(png)) as image:
            self.assertEqual(image.format, "PNG")
            self.assertEqual(zxingcpp.read_barcode(image).bytes, payload.encode("utf-8"))
        with self.assertRaisesRegex(ValueError, "16 KiB"):
            render_session_qrs("క" * 6000, "High", 10, 4, "black", "white")

    def test_batch_encodes_each_non_blank_line_exactly_and_in_order(self):
        options = ("High", 10, 4, "black", "white")
        pngs = render_batch_qrs(" first item \r\n\r\n   \r\nతెలుగు\nhttps://example.test/third\n", *options)
        raw = []
        for png in pngs:
            with Image.open(BytesIO(png)) as image:
                raw.append(zxingcpp.read_barcode(image).bytes)
        self.assertEqual(raw, [b" first item ", "తెలుగు".encode(), b"https://example.test/third"])
        with self.assertRaisesRegex(ValueError, "Line 3"):
            render_batch_qrs("first\n\n" + "a" * 1400, *options)
        with self.assertRaisesRegex(ValueError, "up to 16"):
            render_batch_qrs("entry\n" * 17, *options)
        with self.assertRaisesRegex(ValueError, "at least one"):
            render_batch_qrs("   \n\n", *options)
        with self.assertRaisesRegex(ValueError, "16 KiB"):
            render_batch_qrs("క" * 6000, *options)

    def test_url_mode_preserves_one_complete_link_or_rejects_it(self):
        payload = "https://example.test/పరీక్ష?x=%2F#part"
        options = ("High", 10, 4, "black", "white")
        (png,) = render_session_qrs(payload, *options, single_url=True)
        with Image.open(BytesIO(png)) as image:
            self.assertEqual(zxingcpp.read_barcode(image).bytes, payload.encode())
        long_url = "https://example.test/search?q=" + "a" * 1400
        with self.assertRaisesRegex(ValueError, "too long for one QR code"):
            render_session_qrs(long_url, *options, single_url=True)
        self.assertEqual(len(render_session_qrs(long_url, *options)), 2)
        for bad in ("ftp://example.test", "https:///no-host", "https://example.test:abc", "https://example.test/sp ace"):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "HTTP or HTTPS"):
                render_session_qrs(bad, *options, single_url=True)

    def test_zip_contains_exact_png_members_with_fixed_names_and_order(self):
        pngs = render_batch_qrs("input 1\nతెలుగు", "High", 10, 4, "black", "white")
        packed = pack_qr_pngs(pngs)
        self.assertEqual(pack_qr_pngs(pngs), packed)
        with ZipFile(BytesIO(packed)) as archive:
            self.assertEqual(archive.namelist(), ["qr-1.png", "qr-2.png"])
            self.assertEqual(tuple(archive.read(name) for name in archive.namelist()), pngs)
            self.assertIsNone(archive.testzip())
        with self.assertRaisesRegex(ValueError, "at least two"):
            pack_qr_pngs(pngs[:1])

    def test_invalid_design_options_do_not_write_any_files(self):
        with TemporaryDirectory() as directory:
            base = str(Path(directory) / "synthetic")
            for border, foreground, background, error in (
                (3, "black", "white", "at least 4 modules"),
                (4, "#ffffff", "white", "different foreground"),
                (4, "#034", "#003344", "different foreground"),
            ):
                with self.subTest(border=border, foreground=foreground):
                    with self.assertRaisesRegex(ValueError, error):
                        generate_qr_codes("క" * 500, base, "High", 10, border, foreground, background)
                    self.assertEqual(list(Path(directory).iterdir()), [])

    def test_rejects_different_colors_with_identical_grayscale(self):
        red = "#ff0000"
        green = "#008200"
        self.assertNotEqual(red, green)
        with Image.new("RGB", (2, 1), red) as swatches:
            swatches.putpixel((1, 0), (0, 130, 0))
            with swatches.convert("L") as grayscale:
                self.assertEqual(grayscale.getextrema(), (76, 76))
        for single_url, text in ((False, "తెలుగు QR"), (True, "https://example.test/qr")):
            with self.subTest(single_url=single_url), self.assertRaisesRegex(ValueError, "same brightness"):
                render_session_qrs(text, "High", 9, 4, red, green, single_url=single_url)
        with self.assertRaisesRegex(ValueError, "same brightness"):
            render_batch_qrs("one\ntwo", "High", 9, 4, red, green)

    def test_export_keeps_four_uniform_modules_and_decodes_on_dark_canvas(self):
        foreground = "#17304d"
        background = "#fff4e4"
        for payload in ("https://example.test/qr", "తెలుగు QR పరీక్ష"):
            with self.subTest(payload=payload), TemporaryDirectory() as directory:
                base = str(Path(directory) / "synthetic")
                (path,) = generate_qr_codes(payload, base, "High", 10, 4, foreground, background)
                with Image.open(path) as image:
                    color = image.convert("RGB")
                    width, height = color.size
                    delta = ImageChops.difference(color, Image.new("RGB", color.size, background))
                    self.assertEqual(delta.getbbox(), (40, 40, width - 40, height - 40))
                    canvas = Image.new("RGB", (width + 38, height + 38), "#171717")
                    canvas.paste(color, (19, 19))
                    result = zxingcpp.read_barcode(canvas)
                    self.assertIsNotNone(result)
                    self.assertEqual(result.bytes, payload.encode("utf-8"))

    def test_byte_boundaries_never_split_code_points(self):
        self.assertEqual(split_text("Aక🙂B", 4), ["Aక", "🙂", "B"])
        self.assertEqual(split_text("abcde", 3), ["abc", "de"])
        self.assertEqual(split_text("", 4), [])
        with self.assertRaisesRegex(ValueError, "code point"):
            split_text("🙂", 3)
        with self.assertRaisesRegex(ValueError, "positive"):
            split_text("a", 0)
