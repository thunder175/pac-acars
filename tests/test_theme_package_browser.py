"""Exercise deployment-selected branding through the real Flask application and Chromium."""
from datetime import datetime, timezone
import os
from pathlib import Path
import shutil
import sys
import tempfile
from threading import Thread
from unittest.mock import patch

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from test_display_identity import check_entries
from test_theme_packages import add_artwork, install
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


def visit_calendar(browser, url, client, snapshot):
    """Keep the same browser cache and Flask process through both month changes."""
    context = browser.new_context(base_url=url, service_workers="block")
    try:
        context.route("**/*", lambda r: r.continue_() if r.request.url.startswith(url + "/") else r.abort())
        page = context.new_page()
        page.add_init_script("localStorage.setItem('pac-consent', '1')")
        results = []
        previous = None
        with patch("display_identity.datetime") as clock:
            for year, month, day in [(2026, 11, 30), (2026, 12, 1), (2027, 1, 1)]:
                now = datetime(year, month, day, tzinfo=timezone.utc)
                clock.now.return_value = now
                for entry in ("/", "/static/index.html", "/static/index.html?v=1"):
                    headers = {"If-None-Match": previous} if previous else {}
                    response = client.get(entry, headers=headers)
                    assert response.status_code == 200 and response.data == snapshot.for_date(now).body
                    assert response.cache_control.no_cache
                    etag = response.headers["ETag"]
                    assert client.get(entry, headers={"If-None-Match": etag}).status_code == 304
                previous = etag
                page.goto("/")
                page.wait_for_selector("#homeRoot .hero img.bg")
                values = page.evaluate("""async () => {
                    const hero = document.querySelector('.hero img.bg');
                    await hero.decode();
                    return [hero.currentSrc, document.querySelector('header .brand img').src,
                            document.querySelector('link[rel=icon]').href, hero.srcset];
                }""")
                assert all(src.startswith(url + '/theme-assets/') for src in values[:3])
                assert not values[3]
                results.append(values)
            assert results[0] == results[2]
            assert all(results[0][i] != results[1][i] for i in (0, 1))
            assert results[0][2] == results[1][2]  # missing December icon
            assert client.get(results[1][0]).status_code == 200
            page.evaluate("show('fleet')")
            photo = page.locator('[data-zoom="B77F"] img')
            photo.wait_for()
            src = photo.get_attribute("src")
            assert src.startswith("/theme-assets/")
            assert page.locator('[data-jump="B77F"] img').get_attribute("src") == src
            photo.click()
            assert page.locator("#photoBig").get_attribute("src") == src
    finally:
        context.close()


def exercise(data):
    selector, folder = install(data)
    import display_identity
    import app

    register_pilot(app)
    client = app.app.test_client()
    check_entries(client, app._display_page.body)
    assert client.get("/api/staff/overview").status_code == 401
    assert client.get("/theme-assets/theme.json").status_code == 404
    assert client.get("/theme-assets/unknown.png").status_code == 404
    assert client.get("/static/favicon.png").data == (ROOT / "static/favicon.png").read_bytes()
    # The worker must never re-open an asset on behalf of a request.
    add_artwork(folder)
    seasonal = display_identity.load_page(selector, ROOT / "static")
    (folder / "Company Mark.PNG").unlink()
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
            app._display_page = seasonal
            visit_calendar(browser, url, client, seasonal)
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
