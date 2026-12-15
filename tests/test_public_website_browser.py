"""Public site and authenticated PAC in one Chromium context and one worker."""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from threading import Thread

from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import make_server

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from test_theme_packages import add_artwork, install
from test_training_board import PASSWORD, QuietRequests, register_pilot


def exercise(data):
    _, folder = install(data)
    add_artwork(folder)
    manifest = folder / "theme.json"
    config = json.loads(manifest.read_bytes())
    config["publicWebsite"] = True
    # Keep the legible standard wordmark. Exercise the seasonal background.
    config["seasonal"] = {"12": {"ill-ramp-night": "Snow.jpeg"}}
    manifest.write_text(json.dumps(config))
    site = shutil.copytree(ROOT / "tests/fixtures/public-website", folder / "website")
    import app

    client = app.app.test_client()
    assert client.get("/").data == app._display_page.for_date().body  # preserve initial setup
    pilot = register_pilot(app)
    assert client.get("/api/staff/overview").status_code == 401
    totals = client.get("/api/va/home").json["totals"]
    assert client.get("/website/").data.count(f'<dd>{totals["pilots"]}</dd>'.encode()) >= 1
    assert client.get("/website/assets/js/routes.js").mimetype == "text/javascript"
    assert client.get("/website/flying/").status_code == 200
    assert client.get("/website/").headers["Content-Security-Policy"].startswith("sandbox allow-scripts;")
    assert client.get("/?password=1").data == app._display_page.for_date().body
    server = make_server("127.0.0.1", 0, app.app, threaded=True, request_handler=QuietRequests)
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as driver:
            browser = driver.chromium.launch()
            url = f"http://127.0.0.1:{server.server_port}"
            visit(browser, url, pilot)
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
    (site / "index.html").unlink()
    assert client.get("/website/").headers["Location"] == "/static/index.html"


def visit(browser, url, pilot):
    ctx = browser.new_context(base_url=url, viewport={"width": 1440, "height": 960}, service_workers="block")
    ctx.route("**/*", lambda r: r.continue_() if r.request.url.startswith(url + "/") else r.abort())
    page = ctx.new_page()
    page.set_default_timeout(12000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto("/")
    page.wait_for_url("**/website/")
    assert page.evaluate("window.origin") == "null"
    page.locator("figure img").evaluate("image => image.decode()")
    assert page.evaluate("document.querySelector('figure img').naturalWidth") > 0
    assert page.locator("body").evaluate("el => getComputedStyle(el).backgroundColor") == "rgb(249, 247, 239)"
    page.locator("#next").click()
    assert page.locator("#route").inner_text() == "PANC → RJAA"
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    page.get_by_text("How to join").click()
    page.set_viewport_size({"width": 1440, "height": 960})
    page.wait_for_url("**/website/flying/")
    page.get_by_text("Apply to fly").click()
    expect(page.locator("#ap_name")).to_be_focused(timeout=12000)
    page.locator("#ap_name").fill("Example Applicant")
    page.locator("#ap_email").fill("applicant@example.com")
    page.locator('#applyForm input[name=agree]').check()
    page.locator("#applyForm button[type=submit]").click()
    page.get_by_text("Application received").wait_for()
    page.goto("/#dashboard")
    page.locator("#signinDlg").wait_for()
    assert page.url.startswith(url + "/static/index.html")
    page.evaluate("localStorage.setItem('pac-consent','1')")
    page.goto("/website/")
    page.get_by_text("Pilot login").click()
    page.locator("#si_id").fill(pilot)
    page.locator("#si_pw").fill(PASSWORD)
    page.locator("#signinForm button[type=submit]").click()
    page.wait_for_selector("#pilotBriefing > *")
    assert page.locator("a.brand img").get_attribute("alt") == "Meridian Test Cargo"
    assert page.locator('link[href*="assets/css/site.css"]').count() == 0
    assert ctx.request.get("/api/auth/me").json()["signed_in"]
    assert ctx.request.get("/api/staff/overview").status == 403
    page.goto("/website/")
    assert page.evaluate("""async () => {
        try { localStorage.getItem('pac-theme'); return false; } catch {}
        try { document.cookie; return false; } catch {}
        try { await fetch('/api/auth/me', {credentials:'include'}); return false; } catch {}
        return true;
    }""")
    page.goto("/")
    page.wait_for_selector("#pilotBriefing > *")
    page.locator("#pilotChip").click()
    page.locator("#signOutBtn").click()
    page.wait_for_url("**/website/")
    assert not ctx.request.get("/api/auth/me").json()["signed_in"]
    assert not errors, errors
    ctx.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        os.environ["PAC_DATA_DIR"] = temp
        shutil.copy2(ROOT / "data/runways.json", temp)
        exercise(Path(temp))
    print("ok  public pages, application, login, themed dashboard, session isolation and logout")
