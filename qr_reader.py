from dataclasses import dataclass

from pyzbar.pyzbar import ZBarSymbol, decode
from PIL import Image, ImageOps

QR_SYMBOLS = (ZBarSymbol.QRCODE,)


def _decode_grayscale_qr(image):
    found = decode(image, symbols=QR_SYMBOLS)
    if found:
        return found
    darkest, lightest = image.getextrema()
    if darkest == lightest:
        return found
    # Retry only when the ordinary pass found no QR, so normal results
    # do not incur a second scan or appear twice.
    with ImageOps.invert(image) as reversed_polarity:
        return decode(reversed_polarity, symbols=QR_SYMBOLS)


def _decode_with_alpha(image):
    with Image.new("L", image.size, 255) as white, image.getchannel("A") as alpha:
        white.paste(image, mask=alpha)
        return _decode_grayscale_qr(white)


def _decode_qr_symbols(image):
    # ZBar's grayscale conversion does not composite hidden PNG colors.
    if "A" in image.getbands():
        return _decode_with_alpha(image)
    if "transparency" in image.info:
        with image.convert("RGBA") as rgba:
            return _decode_with_alpha(rgba)
    if image.mode == "L":
        return _decode_grayscale_qr(image)
    with image.convert("L") as gray:
        return _decode_grayscale_qr(gray)


@dataclass(frozen=True)
class QRImageResult:
    readable: bool
    payloads: tuple[str, ...] = ()


def read_qr_image(source):
    """Return QR payloads for one image, separating unreadable files from empty results."""
    payloads = []
    try:
        with Image.open(source, formats=("PNG", "JPEG")) as image:
            for obj in _decode_qr_symbols(image):
                try:
                    payloads.append(obj.data.decode("utf-8"))
                except UnicodeDecodeError:
                    continue
    except (OSError, ValueError, Image.DecompressionBombError):
        return QRImageResult(readable=False)
    return QRImageResult(readable=True, payloads=tuple(payloads))


def read_multiple_qr_codes(sources):
    """Keep the newline-joined text interface for callers that do not need file status."""
    return "\n".join(payload for source in sources for payload in read_qr_image(source).payloads)


def read_large_qr_code_image(path):
    """Read a local image in overlapping tiles and return newline-joined QR text."""
    tile_size = 1000
    overlap = 256
    payloads = []
    try:
        with Image.open(path) as image:
            width, height = image.size
            for x in range(0, width, tile_size):
                for y in range(0, height, tile_size):
                    right = min(x + tile_size, width)
                    bottom = min(y + tile_size, height)
                    left_with_margin = max(0, x - overlap)
                    top_with_margin = max(0, y - overlap)
                    box = (left_with_margin, top_with_margin,
                           min(width, right + overlap), min(height, bottom + overlap))
                    with image.crop(box) as section:
                        for symbol in _decode_qr_symbols(section):
                            rect = symbol.rect
                            center_x = left_with_margin + rect.left + rect.width / 2
                            center_y = top_with_margin + rect.top + rect.height / 2
                            # The core tile containing the center owns this symbol,
                            # even if nearby tiles also scanned it in their margins.
                            if x <= center_x < right and y <= center_y < bottom:
                                try:
                                    payloads.append(symbol.data.decode("utf-8"))
                                except UnicodeDecodeError:
                                    continue
    except (OSError, ValueError, Image.DecompressionBombError):
        pass
    return "\n".join(payloads)
