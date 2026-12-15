"""Filesystem and HTTP boundaries of the optional public site."""
import json
import os
from pathlib import Path
import shutil

from flask import Flask
import pytest

import display_identity
import public_website
from test_theme_packages import install

ROOT = Path(__file__).resolve().parents[1]


def test_selection_and_fallback(tmp_path):
    path, folder = install(tmp_path)
    manifest = folder / "theme.json"
    original = json.loads(manifest.read_bytes())
    site = folder / "website"

    def load(**change):
        manifest.write_text(json.dumps({**original, **change}))
        return display_identity.load_page(path, ROOT / "static")

    standard = load()
    assert standard.website is None
    assert load(publicWebsite=True) == standard
    site.mkdir()
    for bad in (b"", b"no html", b"<html>\xff", b"<html>" + b"x" * 2097152):
        (site / "index.html").write_bytes(bad)
        assert load(publicWebsite=True) == standard
    (site / "index.html").write_text("<html lang='en'>Demo</html>")
    for bad in (False, None, 1, "true", "../", {"path": "/tmp"}):
        assert load(publicWebsite=bad) == standard
    active = load(publicWebsite=True)
    assert active.website == site
    assert b"data-public-website" in active.body and b"Demo</html>" not in active.body
    assert active.etag != standard.etag
    assert load(publicWebsite=True, unknown=True) is None


@pytest.fixture
def website(tmp_path):
    _, folder = install(tmp_path)
    site = shutil.copytree(ROOT / "tests/fixtures/public-website", folder / "website")
    app = Flask(__name__)

    @app.get("/<path:name>")
    def get(name):
        return public_website.serve(site, name, lambda: {"routes": 17})

    return site, app.test_client()


def test_files_and_ranges(website):
    site, client = website
    (site / "assets/clip.mp4").write_bytes(b"0123456789")
    (site / "assets/Type 1.woff2").write_bytes(b"woff")
    (site / "extra.htm").write_bytes(b"<html>{{ untouched }} <!--pac:routes--> <!--pac:private--></html>")
    page = client.get("/extra.htm")
    assert page.data == b"<html>{{ untouched }} 17 <!--pac:private--></html>"
    assert "Access-Control-Allow-Origin" not in page.headers
    assert client.get("/extra.htm", headers={"If-None-Match": page.headers["ETag"]}).status_code == 304
    for path, mime in [("assets/css/site.css", "text/css"), ("assets/js/routes.js", "text/javascript"),
                       ("assets/art/mark.svg", "image/svg+xml"), ("assets/clip.mp4", "video/mp4"),
                       ("assets/Type 1.woff2", "font/woff2")]:
        response = client.get("/" + path)
        assert response.status_code == 200 and response.mimetype == mime
        assert response.data == (site / path).read_bytes()
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["Access-Control-Allow-Origin"] == "*"
        assert client.head("/" + path).content_length == len(response.data)
        assert client.get("/" + path, headers={"If-None-Match": response.headers["ETag"]}).status_code == 304
        response.close()
    part = client.get("/assets/clip.mp4", headers={"Range": "bytes=3-5"})
    assert part.status_code == 206 and part.data == b"345"
    assert part.headers["Content-Range"] == "bytes 3-5/10"
    assert client.get("/assets/clip.mp4", headers={"Range": "bytes=99-"}).status_code == 416
    assert client.post("/extra.htm").status_code == 405


def test_private_files(website):
    site, client = website
    for name in ("settings.json", "script.py", "template.php", "secret_key", ".hidden.js", "map.js.map"):
        (site / name).write_text("private")
        assert client.get("/" + name).status_code == 404
    assert not (site / "logo.png").exists()
    for path in ("../logo.png", "%2e%2e%2flogo.png", "..%5clogo.png", "x/../../logo.png",
                 "../theme.json", "assets/", "NUL.css", "site.css%00.js", "missing.html"):
        assert client.get("/" + path).status_code == 404, path


@pytest.mark.skipif(os.name == "nt", reason="requires Unix links")
def test_link_replacement(website):
    site, client = website
    folder = site.parent
    (site / "escaped.png").symlink_to(folder / "logo.png")
    (site / "images").symlink_to(folder, target_is_directory=True)
    os.link(folder / "logo.png", site / "copy.png")
    for path in ("escaped.png", "images/logo.png", "copy.png"):
        assert client.get("/" + path).status_code == 404
    site.rename(folder / "other")
    site.symlink_to(folder / "other", target_is_directory=True)
    assert not public_website.available(site)
    assert client.get("/assets/css/site.css").status_code == 404
