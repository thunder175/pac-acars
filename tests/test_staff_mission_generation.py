"""Exercise the Staff cargo settings against the real site in Chromium."""
import os
from pathlib import Path
import shutil
import sys
import tempfile
from threading import Thread

from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import make_server

ROOT = Path(__file__).resolve().parents[1]


def exercise(url):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context(base_url=url, viewport={"width": 1366, "height": 900})
        context.route("**/*", lambda route: route.continue_() if route.request.url.startswith(url) else route.abort())
        assert context.request.post("/api/auth/setup", data={"password": "B1-Browser-Test-Staff"}).ok
        assert context.request.post("/api/settings", data={"cargo_orders_enabled": False}).ok
        page = context.new_page()
        page.set_default_timeout(10000)
        staff = page.locator("#staffBody")

        def open_generation():
            page.get_by_role("tab", name="Cargo", exact=True).click()
            page.get_by_role("tab", name="Mission Generation", exact=True).click()

        page.goto("/#staff")
        page.locator("#consentOk").click()
        open_generation()
        size = staff.get_by_label("Live mission board size")
        local = staff.get_by_label("Minimum local departure target")
        express = staff.get_by_label("Express", exact=True)
        expect(size).to_have_value("14")
        expect(local).to_have_value("3")
        size.fill("2")
        staff.get_by_role("button", name="Save", exact=True).click()
        expect(staff.get_by_role("status")).to_contain_text("cannot exceed")
        local.fill("1")
        express.fill("0.5")
        staff.get_by_role("button", name="Save", exact=True).click()
        expect(staff.get_by_role("status")).to_contain_text("Saved")

        page.reload()
        open_generation()
        expect(size).to_have_value("2")
        expect(express).to_have_value("0.5")
        page.set_viewport_size({"width": 375, "height": 812})
        assert staff.evaluate("el => el.scrollWidth <= el.clientWidth + 1")
        staff.get_by_role("button", name="Restore Defaults").click()
        expect(size).to_have_value("14")
        expect(express).to_have_value("1")
        staff.get_by_role("button", name="Save", exact=True).click()
        expect(staff.get_by_role("status")).to_contain_text("Saved")

        page.get_by_role("tab", name="Cargo stock", exact=True).click()
        interval = staff.get_by_label("Restock interval (minutes)")
        expect(interval).to_have_value("30")
        interval.fill("90")
        with page.expect_response(lambda r: r.url.endswith("/api/staff/cargo-stock") and r.ok):
            staff.get_by_role("button", name="Save", exact=True).click()
        expect(interval).to_have_value("90")
        with page.expect_response(lambda r: r.url.endswith("/api/staff/cargo-stock/restock") and r.ok):
            staff.get_by_role("button", name="Restock now").click()
        assert context.request.get("/api/staff/cargo-stock").json()["policy"]["interval_minutes"] == 90
        browser.close()


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    with tempfile.TemporaryDirectory(prefix="pac-staff-missions-") as data:
        os.environ.update(PAC_DATA_DIR=data, PAC_STAGING="1")
        shutil.copy2(ROOT / "data" / "runways.json", data)
        import app

        server = make_server("127.0.0.1", 0, app.app, threaded=True)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            exercise(f"http://127.0.0.1:{server.server_port}")
            print("Staff mission generation and cargo stock checks passed on desktop and mobile.")
        finally:
            server.shutdown()
            thread.join()
