# QR Code Generator and Reader

This project is a Streamlit application designed for generating, reading, and scanning QR codes. It provides an intuitive interface for users to create custom QR codes, decode QR codes from images, and decode QR codes from a photo captured by the browser. This tool is ideal for users who need to quickly and easily work with QR codes without using complex software.

## Features

1. **Generate QR Code**: Create custom QR codes with different data types and colors.
2. **Read QR Code**: Decode QR codes from uploaded images.
3. **Scan QR Code**: Decode a single photo captured by the browser camera.

## Detailed Explanation of Functionalities

### Generate QR Code
- **Description**: Allows users to create custom QR codes with different data types and colors.
- **Usage**: Enter the text or URL, choose the error correction level, box size, border, and colors, then click "Generate". The web form accepts up to 16 KiB of UTF-8 text. URL mode creates one QR code for a complete HTTP or HTTPS link, or reports that it does not fit at the selected correction level. Links are not opened or rewritten. In Text mode, long input may produce several independent QR codes in order. Batch mode creates one QR per non-blank line, up to 16 lines; if one line cannot fit, the batch reports the line number and does not produce a partial result. The app splits on UTF-8 character boundaries using the byte capacity for the selected error correction level. Keep a clear border of at least four modules and use different colors that also differ in grayscale brightness. Dark modules on a light background are recommended. To recover the original text, upload every part of a multipart Text result in order under Read QR Code and select **Join text fragments without adding line breaks**. Prepared downloads stay in the current Streamlit session across reruns. When a result contains multiple images, choose **Prepare ZIP of all QR codes** to download them together or keep downloading PNGs individually. Downloading a prepared PNG or ZIP does not rerun the app. The web app does not write new generated or uploaded images to a shared folder or display saved QR history.

### Read QR Code
- **Description**: Decodes QR symbols from uploaded images; ignores other barcode types.
- **Usage**: Upload one or more PNG or JPEG images. Results stay in upload order and show each QR payload separately. Transparent PNGs are read against a white background. If the normal scan finds nothing, the reader can retry with the light and dark areas reversed. Dark modules on a light background are still recommended for compatibility with other scanners. The app distinguishes an unreadable file from a valid image with no readable QR code. Copy a result using its text block on HTTPS or localhost, or download all decoded text as UTF-8. The download follows the displayed order and puts a newline between separate payloads by default. If every image has one readable QR code, you can join ordered text fragments without adding separators. This keeps existing whitespace and does not infer the original order. Links are not opened automatically. The app reuses results for unchanged uploads within the current browser session. Clearing the uploads or leaving Read QR Code clears these results.

For local scripts, `qr_reader.read_large_qr_code_image(path)` uses overlapping tiles and returns newline-separated text. It keeps separate symbols with the same payload. A symbol and its clear border still need to fit in the scan region around its center.

### Scan QR Code
- **Description**: Uses a photo from the device running the browser, not the server's camera. This is not continuous scanning.
- **Usage**: In Scan QR Code, allow camera access in the browser and take a clear photo. Use HTTPS or localhost for browser camera access. If the camera is unavailable or permission is denied, switch to Read QR Code and upload a PNG or JPEG.

## Getting Started

### Prerequisites
- Ensure you have Python installed on your machine. You can download it from [python.org](https://www.python.org/downloads/).

- Image uploads and camera photos use ZBar through pyzbar. See the [native install instructions](https://github.com/NaturalHistoryMuseum/pyzbar#installation) for your OS.
- Install required dependencies using the command below. Ensure `requirements.txt` is present in the project directory.

   ```sh
   pip install -r requirements.txt
   ```

## Installation
1. Clone the repository:
   ```sh
   git clone https://github.com/ysathyasai/QR-Code.git
   ```
2. Navigate to the project directory in your terminal:
   ```sh
   cd QR-Code
   ```

3. Install the dependencies:
   ```sh
   pip install -r requirements.txt
   ```

4. Run the Streamlit application:
   ```sh
   streamlit run QR-Code.py
   ```

5. Open your web browser and go to [http://localhost:8501](http://localhost:8501) to access the application (or any other localhost server provided in your terminal).

## Usage
1. **Generate QR Code**: Select the "Generate QR Code" option from the sidebar, fill in the required details, and click the "Generate" button.
2. **Read QR Code**: Select the "Read QR Code" option from the sidebar, upload images and check the result for each one.
3. **Scan QR Code**: Select the "Scan QR Code" option from the sidebar, take a photo in the browser, or use the upload fallback.

## Offline generator tests

Install `requirements-test.txt` into a Python 3.12 virtual environment and run `python -m unittest -v test_qr_unicode`. These tests generate synthetic PNGs into temporary directories and decode them independently. The [QR round-trip workflow](.github/workflows/qr-roundtrip.yml) runs the same checks on Windows and Linux for pushes to main and pull requests from branches in this repository. The Linux native app job also runs the Streamlit and ZBar tests. Both jobs check out only the source and test files they need. No saved QR files, webcam, or deployed app are used. To check session-only generation and uploaded-image decoding locally, install the app and test dependencies and native ZBar, then run `python -m unittest -v test_qr_session` with Streamlit 1.68.0 and Python 3.12. These app tests use temporary folders and synthetic image and camera inputs. They do not access physical camera hardware. The Linux job also starts the app on loopback and uses headless Chrome to check sidebar navigation at mobile and desktop widths and verify real PNG and ZIP downloads.

## License

This project is licensed under the Apache License 2.0. See the [LICENSE](https://github.com/ysathyasai/QR-Code/blob/main/LICENSE) file for details.

## Contributions

Any improvements, corrections, contributions, or ideas are always welcome! Feel free to open an issue or submit a pull request. For any questions or inquiries, please contact [ysathyasai.dev@gmail.com](mailto:ysathyasai.dev@gmail.com).
