"""Loopback smoke test for Streamlit navigation using preinstalled Chrome."""
from pathlib import Path
from shutil import which
import socket
import subprocess
import sys
from tempfile import TemporaryFile
import time
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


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
