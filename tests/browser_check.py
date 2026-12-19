"""Standalone browser smoke test. Only operates on a private temporary database."""
import os
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
import threading
import time

from playwright.sync_api import sync_playwright, expect
import uvicorn


def check(url):
    screenshots = Path("tmp")
    screenshots.mkdir(exist_ok=True)
    errors = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width":1440,"height":960})
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.on("console", lambda m: errors.append(m.text[:250]) if m.type=="error" else None)
        page.on("response", lambda r: errors.append(str(r.status)) if r.status >=400 else None)
        page.on("request", lambda r: errors.append("external request") if not r.url.startswith(url) else None)
        page.set_default_timeout(7000)
        try:
            page.goto(url)
            page.get_by_text("Simulated data").wait_for()
            for w,h in [(1440,960),(768,1000),(375,830)]:
                page.set_viewport_size({"width":w,"height":h})
                page.wait_for_timeout(900)
                page.screenshot(path=screenshots/f"cdpr-{w}.png",full_page=True)
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"),w
                assert page.locator(".plot .main-svg").count()>=2
            def click(name):
                page.get_by_role("button", name=name, exact=True).click()
            click("60s")
            click("Pause graphs")
            click("Resume graphs")
            click("View all")
            page.keyboard.press("Escape")
            click("Simulated data")
            click("Refresh ports")
            click("Close")
            click("Settings")
            page.locator("input").press("ArrowRight")
            click("Save")
            page.wait_for_timeout(400)
            click("In-app motion alerts")
            click("Calibrate")
            click("Begin calibration")
            page.locator("progress").wait_for()
            page.locator("progress").wait_for(state="detached",timeout=16000)
            click("Start test")
            click("Start recording")
            page.wait_for_timeout(1100)
            click("Stop test")
            click("Test sessions")
            with page.expect_download() as out:
                page.get_by_text("Export CSV").click()
            assert "Simulator,Walking" in out.value.path().read_text()
            click("Delete data")
            click("Delete permanently")
            expect(page.get_by_text("No recordings",exact=False)).to_be_visible()
            click("Monitor")
        finally:
            print("Errors:",errors[:6])
            browser.close()
        assert not errors
        print("Passed browser checks")


if __name__=="__main__":
    with TemporaryDirectory() as folder, socket.socket() as sock:
        os.environ["CDPR_DATA_DIR"] = folder
        sock.bind(("127.0.0.1",0))
        port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config("backend.server:app",log_level="warning",port=port))
        thread = threading.Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(.1)
            assert server.started
            check(f"http://127.0.0.1:{port}")
        finally:
            server.should_exit=True
            thread.join(timeout=8)
