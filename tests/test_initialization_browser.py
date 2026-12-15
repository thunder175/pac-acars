"""An unstocked independent airline supports setup, fleet browsing and applications."""
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
from threading import Thread

from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import make_server

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from test_training_board import QuietRequests


def exercise(data):
    fixture = json.loads((ROOT / "tests/fixtures/independent_airline.json").read_text())
    (data / "airline_init.json").write_text(json.dumps(dict(fixture, airframes=[], routes=[])))
    import app
    server = make_server("127.0.0.1", 0, app.app, threaded=True, request_handler=QuietRequests)
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as driver:
            browser = driver.chromium.launch()
            url = f"http://127.0.0.1:{server.server_port}"
            errors = []
            for staff in (True, False):
                page = browser.new_page()
                page.on("pageerror", errors.append)
                page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(url + "/") else route.abort())
                page.goto(url)
                if staff:
                    expect(page.locator("#setupId")).to_have_text("EX0041")
                    assert page.request.post(url + "/api/auth/setup", data={"password": secrets.token_hex(16)}).ok
                    page.goto(url + "/?pilot=1#fleet")
                    expect(page.locator("#fleetRoot .fleet-sum")).to_contain_text("Aircraft types0")
                    assert page.evaluate("S.checkrideId") == "XFT001"
                else:
                    expect(page.locator("#ap_hub option")).to_have_count(2)
                    assert page.locator("#ap_hub option").evaluate_all("items => items.map(x => x.value)") == fixture["hubs"]
                page.close()
            assert not errors, errors
            browser.close()
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        os.environ.update(PAC_DATA_DIR=temp, PAC_STAGING="1")
        exercise(Path(temp))
    print("ok  independent founder, empty fleet and hub selector")
