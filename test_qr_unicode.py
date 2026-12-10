"""Offline round-trips through an independent QR decoder."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image
import zxingcpp

from qr_generator import generate_qr_codes, split_text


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

    def test_byte_boundaries_never_split_code_points(self):
        self.assertEqual(split_text("Aక🙂B", 4), ["Aక", "🙂", "B"])
        self.assertEqual(split_text("abcde", 3), ["abc", "de"])
        self.assertEqual(split_text("", 4), [])
        with self.assertRaisesRegex(ValueError, "code point"):
            split_text("🙂", 3)
        with self.assertRaisesRegex(ValueError, "positive"):
            split_text("a", 0)
