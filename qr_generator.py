import qrcode  # Import the qrcode library to generate QR codes
import os  # Import os for file operations
from PIL import ImageColor

QR_MIN_BORDER = 4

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


def generate_qr_codes(data, base_filename, error_correction, box_size, border, fg_color, bg_color):
    """
    Generates QR codes from the given data and saves them as images.
    
    Parameters:
    data (str): The input data to encode in the QR codes.
    base_filename (str): The base filename for the saved QR code images.
    error_correction (str): The error correction level for the QR codes.
    box_size (int): The size of each box in the QR code.
    border (int): The size of the border around the QR code.
    fg_color (str): The foreground color of the QR code.
    bg_color (str): The background color of the QR code.
    
    Returns:
    list: A list of filenames for the generated QR code images.
    
    This function generates QR codes from the given data. It splits the data
    into chunks if it is too long to fit into a single QR code. Each QR code
    is customized with the specified error correction level, box size, border,
    and colors. The generated QR code images are saved with a unique filename,
    and the filenames are returned.
    """
    if border < QR_MIN_BORDER:
        raise ValueError(f"Use a clear border of at least {QR_MIN_BORDER} modules.")
    foreground = ImageColor.getcolor(fg_color, "RGB")
    background = ImageColor.getcolor(bg_color, "RGB")
    if foreground == background:
        raise ValueError("Choose different foreground and background colors.")

    filenames = []  # List to store the filenames of the generated QR codes
    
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
    
    chunks = split_text(data, max_bytes[error_correction_map[error_correction]])
    
    # Iterate over each chunk to generate a QR code
    for i, chunk in enumerate(chunks):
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
        
        # Generate a unique filename for the QR code image
        filename = f"{base_filename}_{i+1}.png"
        
        # Save the QR code image to the specified filename
        img.save(filename)
        
        # Add the filename to the list of filenames
        filenames.append(filename)
    
    # Return the list of filenames for the generated QR codes
    return filenames