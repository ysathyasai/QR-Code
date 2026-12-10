"""Loopback smoke test for Streamlit navigation using preinstalled Chrome."""
from io import BytesIO
from pathlib import Path
from shutil import which
import socket
import subprocess
import sys
from tempfile import TemporaryFile
import time
from urllib.request import urlopen
from zipfile import ZipFile

from playwright.sync_api import expect, sync_playwright
from streamlit.proto.BackMsg_pb2 import BackMsg


def check_navigation(browser, origin, width):
    with browser.new_context(
        viewport={"width": width, "height": 780}, has_touch=width < 500
    ) as context:
        context.route("**/*", lambda route: route.continue_()
                      if route.request.url.startswith(origin + "/") else route.abort())
        page = context.new_page()
        page.goto(origin)
        expect(page.get_by_role("heading", name="Generate QR Code")).to_be_visible()
        collapse = page.get_by_test_id("stSidebarCollapseButton").locator("button")
        expand = page.get_by_test_id("stExpandSidebarButton")
        if width < 500:
            if collapse.is_visible():
                collapse.click()
            expect(expand).to_be_visible()
            # Reapply the previous app rule and confirm it makes the control invisible.
            old_rule = page.add_style_tag(content="header {visibility: hidden;}")
            expect(expand).to_have_css("visibility", "hidden")
            old_rule.evaluate("(rule) => rule.remove()")
            expect(expand).to_be_visible()
            print("Old header rule makes the sidebar control invisible at 360px.", flush=True)
            expand.click()
            print("Sidebar reopened at 360px.", flush=True)

        for choice, heading in (
            ("Read QR Code", "Read QR Code"),
            ("Scan QR Code", "Scan QR Code from a photo"),
            ("Generate QR Code", "Generate QR Code"),
        ):
            item = page.get_by_text(choice, exact=True)
            # Streamlit can auto-collapse the sidebar after selection on narrow screens.
            if expand.is_visible():
                expand.click()
            item.click()
            expect(page.get_by_role("heading", name=heading)).to_be_visible()
        print(f"All three views reached at {width}px.", flush=True)


def check_prepared_downloads(browser, origin):
    with browser.new_context(viewport={"width": 1280, "height": 780}, accept_downloads=True) as context:
        context.route("**/*", lambda route: route.continue_()
                      if route.request.url.startswith(origin + "/") else route.abort())
        page = context.new_page()
        reruns = []

        def record_frame(payload):
            if isinstance(payload, bytes) and BackMsg.FromString(payload).WhichOneof("type") == "rerun_script":
                reruns.append(True)

        page.on("websocket", lambda ws: ws.on("framesent", record_frame))
        page.goto(origin)
        page.get_by_role("textbox", name="Enter data to encode").fill("క" * 1100)
        page.get_by_role("button", name="Generate", exact=True).click()
        png_buttons = page.get_by_role("button", name="Download QR Code", exact=True)
        expect(png_buttons).to_have_count(2)
        zip_button = page.get_by_role("button", name="Download all QR codes (ZIP)")
        expect(zip_button).to_have_count(0)
        page.get_by_role("button", name="Prepare ZIP of all QR codes").click()
        expect(zip_button).to_be_visible()
        count_before = len(reruns)
        assert count_before >= 3, "Expected initial render, generate, and ZIP preparation requests"

        def download(button):
            with page.expect_download() as event:
                button.click()
            item = event.value
            return item.suggested_filename, item.path().read_bytes()

        images = dict(download(button) for button in png_buttons.all())
        assert sorted(images) == ["qr-1.png", "qr-2.png"]
        zip_name, data = download(zip_button)
        assert zip_name == "qr-codes.zip"
        with ZipFile(BytesIO(data)) as archive:
            assert archive.namelist() == ["qr-1.png", "qr-2.png"]
            assert {name: archive.read(name) for name in archive.namelist()} == images
        assert len(reruns) == count_before, "Prepared downloads requested a Streamlit rerun"
        print("Chrome downloaded 2 PNGs and the matching ZIP with zero extra rerun requests.", flush=True)


def main():
    chrome = which("google-chrome") or which("chromium")
    if not chrome:
        raise RuntimeError("Install Google Chrome or Chromium to run the browser check.")
    app = Path(__file__).with_name("QR-Code.py").resolve()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    origin = f"http://127.0.0.1:{port}"
    with TemporaryFile() as log:
        process = subprocess.Popen([
            sys.executable, "-m", "streamlit", "run", str(app),
            "--server.address=127.0.0.1", f"--server.port={port}",
            "--server.headless=true", "--browser.gatherUsageStats=false",
        ], cwd=app.parent, stdout=log, stderr=log)
        try:
            for _ in range(60):
                try:
                    with urlopen(origin + "/_stcore/health", timeout=0.25) as response:
                        if response.read() == b"ok":
                            break
                except OSError:
                    pass
                time.sleep(0.15)
            else:
                raise RuntimeError("Streamlit did not become ready on loopback.")
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(executable_path=chrome, headless=True)
                try:
                    for width in (360, 1280):
                        check_navigation(browser, origin, width)
                    check_prepared_downloads(browser, origin)
                finally:
                    browser.close()
        except Exception:
            log.seek(0)
            print(log.read().decode("utf-8", errors="replace"), file=sys.stderr)
            raise
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == "__main__":
    main()
