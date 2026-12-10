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
    """
    Reads and decodes a QR code from a large image file by splitting it into smaller sections.
    
    Parameters:
    path (str): The file path to the large QR code image.
    
    Returns:
    str: The decoded data from the QR code.
    
    This function reads a large QR code image by splitting it into smaller sections
    and then decoding each section. The decoded data is concatenated and returned.
    """
    decoded_data = []
    
    try:
        # Open the large image file
        img = Image.open(path)
        width, height = img.size
        
        # Define the size of each section
        section_size = 1000  # Adjust this value based on the size of your QR codes
        
        # Split the image into smaller sections
        for i in range(0, width, section_size):
            for j in range(0, height, section_size):
                box = (i, j, i + section_size, j + section_size)
                section = img.crop(box)
                
                # Decode the QR code from the section
                decoded_objects = _decode_qr_symbols(section)
                
                # Extract the decoded data and add it to the list
                for obj in decoded_objects:
                    decoded_data.append(obj.data.decode('utf-8'))
    
    except Exception as e:
        print(f"Error decoding large QR code from file {path}: {e}")
    
    # Concatenate the decoded data into a single string
    return '\n'.join(decoded_data)