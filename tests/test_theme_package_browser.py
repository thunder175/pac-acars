"""Exercise deployment-selected branding through the real Flask application and Chromium."""
import os
from pathlib import Path
import shutil
import sys
import tempfile
from threading import Thread

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from test_display_identity import check_entries
from test_theme_packages import install
from test_training_board import QuietRequests, register_pilot


def visit(browser, url, design, entry):
    context = browser.new_context(base_url=url, color_scheme="light", service_workers="block")
    try:
        context.route("**/*", lambda r: r.continue_() if r.request.url.startswith(url + "/") else r.abort())
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.add_init_script(f"""if (self === top) {{
            localStorage.setItem('pac-theme', 'auto');
            localStorage.setItem('pac-design', '{design}');
            localStorage.setItem('pac-consent', '1');
            localStorage.setItem('pac-dispatch-layout', 'fixture');
        }}""")
        page.goto(entry)
        page.wait_for_selector("#homeRoot .hero img.wm")
        assert page.title() == "Meridian Test Cargo · Flight Operations"
        assert page.locator(".brand img").first.get_attribute("alt") == "Meridian Test Cargo"
        assert page.evaluate("""async () => {
            const brand = document.querySelector('a.brand');
            const paths = [brand.dataset.logo, brand.querySelector('img').src, document.querySelector('link[rel=icon]').href];
            for (const path of paths) {
                const img = new Image();
                img.src = path;
                await img.decode();
                if (!img.src.startsWith(location.origin + '/theme-assets/')) return false;
            }
            return document.querySelector('.hero img.wm').src === paths[1]
              && document.querySelector('.sf-brand img').src === paths[1]
              && JSON.parse(document.querySelector('script[type="application/ld+json"]').textContent).logo === paths[0];
        }""")
        for mode, brand in (("light", "#005A59"), ("dark", "#007A75")):
            page.emulate_media(color_scheme=mode)
            page.wait_for_function("m => document.documentElement.dataset.theme === m", arg=mode)
            assert page.evaluate("""() => {
                const s = getComputedStyle(document.documentElement);
                return ['--brand','--error','--maintenance-grounded','--cargo-critical','--focus-ring',
                        '--flight-failed'].map(k => s.getPropertyValue(k).trim());
            }""") == [brand, "#C80000", "#C80000", "#C80000", "#F2A900", "#C80000"]
        page.evaluate("show('fleet')")
        page.wait_for_selector("#view-fleet .fleet-jump")
        assert page.evaluate("""() => [document.documentElement.dataset.design, localStorage['pac-design'],
              localStorage['pac-theme'], localStorage['pac-dispatch-layout']]""") == [design, design, "auto", "fixture"]
        assert not errors, errors
    finally:
        context.close()


def exercise(data):
    _, folder = install(data)
    import app

    register_pilot(app)
    client = app.app.test_client()
    check_entries(client, app._display_page.body)
    assert client.get("/api/staff/overview").status_code == 401
    assert client.get("/theme-assets/theme.json").status_code == 404
    assert client.get("/theme-assets/unknown.png").status_code == 404
    assert client.get("/static/favicon.png").data == (ROOT / "static/favicon.png").read_bytes()
    # The worker must never re-open an asset on behalf of a request.
    (folder / "logo.png").unlink()
    for digest, data in app._display_page.images.items():
        path = f"/theme-assets/{digest}.png"
        r = client.get(path)
        assert r.data == data and r.mimetype == "image/png" and r.cache_control.immutable
        assert r.headers["X-Content-Type-Options"] == "nosniff"
        assert client.get(path, headers={"If-None-Match": r.headers["ETag"]}).status_code == 304
    server = make_server("127.0.0.1", 0, app.app, threaded=True, request_handler=QuietRequests)
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as driver:
            browser = driver.chromium.launch()
            url = f"http://127.0.0.1:{server.server_port}"
            visit(browser, url, "classic", "/")
            visit(browser, url, "loadsheet", "/static/index.html")
            browser.close()
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        os.environ["PAC_DATA_DIR"] = temp
        shutil.copy2(ROOT / "data/runways.json", temp)
        exercise(Path(temp))
    print("ok  package assets, preferences, automatic modes and fleet navigation")
