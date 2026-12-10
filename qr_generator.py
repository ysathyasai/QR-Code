import qrcode  # Import the qrcode library to generate QR codes
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import ZIP_STORED, ZipFile, ZipInfo
from PIL import ImageColor

QR_MIN_BORDER = 4
QR_SESSION_MAX_BYTES = 16 * 1024
QR_BATCH_MAX_ITEMS = 16

def split_text(text, max_bytes):
    """Split Unicode text by UTF-8 byte capacity without breaking code points."""
    if max_bytes < 1:
        raise ValueError("QR byte limit must be positive.")
    chunks = []
    start = used = 0
    for index, character in enumerate(text):
        width = len(character.encode("utf-8"))
        if width > max_bytes:
            raise ValueError("A Unicode code point exceeds the QR byte limit.")
        if used + width > max_bytes:
            chunks.append(text[start:index])
            start, used = index, 0
        used += width
    if used:
        chunks.append(text[start:])
    return chunks


def _iter_qr_pngs(data, error_correction, box_size, border, fg_color, bg_color, *, single=False):
    """Render validated QR parts without touching the filesystem."""
    if border < QR_MIN_BORDER:
        raise ValueError(f"Use a clear border of at least {QR_MIN_BORDER} modules.")
    foreground = ImageColor.getcolor(fg_color, "RGB")
    background = ImageColor.getcolor(bg_color, "RGB")
    if foreground == background:
        raise ValueError("Choose different foreground and background colors.")
    if ImageColor.getcolor(fg_color, "L") == ImageColor.getcolor(bg_color, "L"):
        raise ValueError("These colors have the same brightness in grayscale. Choose a darker foreground or a lighter background.")

    # Map error correction level to qrcode constants
    error_correction_map = {
        "Low": qrcode.constants.ERROR_CORRECT_L,
        "Medium": qrcode.constants.ERROR_CORRECT_M,
        "Quartile": qrcode.constants.ERROR_CORRECT_Q,
        "High": qrcode.constants.ERROR_CORRECT_H,
    }
    
    # Version 40 byte-mode capacity for each error correction level.
    max_bytes = {
        qrcode.constants.ERROR_CORRECT_L: 2953,
        qrcode.constants.ERROR_CORRECT_M: 2331,
        qrcode.constants.ERROR_CORRECT_Q: 1663,
        qrcode.constants.ERROR_CORRECT_H: 1273,
    }
    
    chunks = (data,) if single else split_text(data, max_bytes[error_correction_map[error_correction]])
    
    # Iterate over each chunk to generate a QR code
    for chunk in chunks:
        # Create a QRCode object with the specified parameters
        qr = qrcode.QRCode(
            version=None,
            error_correction=error_correction_map[error_correction],
            box_size=box_size,
            border=border,
        )
        
        # Add the chunk of data to the QR code
        qr.add_data(chunk)
        qr.make(fit=True)  # Adjust the QR code to fit the data
        
        # Generate the QR code image with the specified foreground and background colors
        img = qr.make_image(fill_color=foreground, back_color=background).convert("RGB")
        
        with BytesIO() as buffer:
            img.save(buffer, "PNG")
            yield buffer.getvalue()


def _check_http_url(data):
    error = "Enter one complete HTTP or HTTPS URL without spaces."
    if '\\' in data or any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in data):
        raise ValueError(error)
    try:
        parts = urlsplit(data)
        _ = parts.port  # Access also validates a supplied port.
    except ValueError:
        raise ValueError(error) from None
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError(error)


def _check_session_size(data):
    if len(data.encode("utf-8")) > QR_SESSION_MAX_BYTES:
        raise ValueError("Enter at most 16 KiB of UTF-8 text at a time.")


def render_batch_qrs(data, error_correction, box_size, border, fg_color, bg_color):
    """Render one complete QR per nonblank line or fail the entire batch."""
    _check_session_size(data)
    items = [(number, line) for number, line in enumerate(data.splitlines(), 1) if line.strip()]
    if not items:
        raise ValueError("Enter at least one non-blank line.")
    if len(items) > QR_BATCH_MAX_ITEMS:
        raise ValueError(f"Use up to {QR_BATCH_MAX_ITEMS} non-blank lines per batch.")
    output = []
    for number, line in items:
        try:
            (png,) = _iter_qr_pngs(line, error_correction, box_size, border, fg_color, bg_color, single=True)
        except qrcode.exceptions.DataOverflowError:
            raise ValueError(f"Line {number} is too long for one QR code at the selected error correction level.") from None
        output.append(png)
    return tuple(output)


def render_session_qrs(data, error_correction, box_size, border, fg_color, bg_color, *, single_url=False):
    """Keep bounded PNG downloads in the current session."""
    _check_session_size(data)
    if single_url:
        _check_http_url(data)
    try:
        return tuple(_iter_qr_pngs(data, error_correction, box_size, border, fg_color, bg_color, single=single_url))
    except qrcode.exceptions.DataOverflowError:
        if single_url:
            raise ValueError("This URL is too long for one QR code at the selected error correction level. "
                             "Use a shorter link or a lower error correction level.") from None
        raise


def qr_filename(index):
    return f"qr-{index}.png"


def pack_qr_pngs(pngs):
    """Archive already prepared PNG bytes without names from user input."""
    if len(pngs) < 2:
        raise ValueError("A ZIP download needs at least two prepared QR codes.")
    with BytesIO() as buffer:
        with ZipFile(buffer, "w", compression=ZIP_STORED) as archive:
            for index, png in enumerate(pngs, 1):
                entry = ZipInfo(qr_filename(index))  # Fixed timestamp for consistent bytes.
                entry.create_system = 0
                archive.writestr(entry, png)
        return buffer.getvalue()


def generate_qr_codes(data, base_filename, error_correction, box_size, border, fg_color, bg_color):
    """Write explicitly requested QR PNGs for file-based callers, not the web app."""
    names = []
    for index, png in enumerate(_iter_qr_pngs(data, error_correction, box_size, border, fg_color, bg_color), 1):
        path = f"{base_filename}_{index}.png"
        Path(path).write_bytes(png)
        names.append(path)
    return names
