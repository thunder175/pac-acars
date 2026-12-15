"""Theme input, publication and fallback tests using only disposable installation data."""
import json
import os
from pathlib import Path
import shutil

from PIL import Image

import display_identity as themes

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "static"
FIXTURE = ROOT / "tests/fixtures/themes/meridian-test"


def install(data):
    folder = data / "themes" / FIXTURE.name
    shutil.copytree(FIXTURE, folder)
    path = data / "display_identity.json"
    path.write_text(json.dumps({"theme": FIXTURE.name}))
    return path, folder


def test_selection(tmp_path):
    path, folder = install(tmp_path)
    for name in ("no-manifest", "not a key", "pac", "pac-default", "X"):
        (folder.parent / name).mkdir()
    assert themes.discover(folder.parent) == {FIXTURE.name: folder}
    for value in ("", "../meridian-test", "https://example.org", "/tmp", "missing", None, 3, {}):
        path.write_text(json.dumps({"theme": value}))
        assert themes.load_page(path, STATIC) is None
    for raw in ('{"theme":"meridian-test","displayName":"override"}',
                '{"theme":"unknown","theme":"meridian-test"}'):
        path.write_text(raw)
        assert themes.load_page(path, STATIC) is None


def test_manifest(tmp_path):
    path, folder = install(tmp_path)
    manifest = folder / "theme.json"
    defaults = json.loads(manifest.read_bytes())
    for changes in ({"schemaVersion": 2}, {"presentationApi": True}, {"revision": 0},
                    {"id": "other"}, {"displayName": "<b>unsafe</b>"}, {"script": "alert()"},
                    {"logo": "../image.png"}, {"palette": {}}, {"palette": {"--red": "#ffffff"}},
                    {"darkPalette": {"--focus-ring": "#ff0000"}}, {"palette": {"--error": "#008800"}},
                    {"palette": {"--action": "url(https://example.org)"}},
                    {"palette": {"--brand": "#112233;display:none"}}):
        manifest.write_text(json.dumps({**defaults, **changes}))
        assert themes.load_page(path, STATIC) is None, changes
    manifest.write_bytes(b" " * 32769)
    assert themes.load_page(path, STATIC) is None


def test_files(tmp_path):
    path, folder = install(tmp_path)
    for name in ("theme.json", "favicon.png", "logo.png", "wordmark.png"):
        f = folder / name
        saved = f.rename(tmp_path / name)
        assert themes.load_page(path, STATIC) is None
        if os.name != "nt":
            f.symlink_to(saved)
            assert themes.load_page(path, STATIC) is None
            f.unlink()
        saved.rename(f)
    logo = folder / "logo.png"
    for bad in (b"", b"<svg/>", b"x" * 1048577, logo.read_bytes()[:60]):
        logo.write_bytes(bad)
        assert themes.load_page(path, STATIC) is None
    Image.new("RGB", (2049, 10)).save(logo)
    assert themes.load_page(path, STATIC) is None
    if os.name != "nt":
        folder.rename(tmp_path / "old")
        folder.symlink_to(FIXTURE, target_is_directory=True)
        assert themes.load_page(path, STATIC) is None
        folder.unlink()
        folder.parent.rmdir()
        folder.parent.symlink_to(FIXTURE.parent, target_is_directory=True)
        assert themes.load_page(path, STATIC) is None


def test_snapshot(tmp_path):
    path, folder = install(tmp_path)
    page = themes.load_page(path, STATIC)
    assert page == themes.load_page(path, STATIC)
    assert len(page.images) == 3
    assert b"Meridian Test Cargo" in page.body and b"--brand:#005A59" in page.body
    assert all(digest.encode() in page.body for digest in page.images)
    assert b"theme.json" not in page.body
    manifest = folder / "theme.json"
    obj = json.loads(manifest.read_bytes())
    obj["palette"]["--brand"] = "#ff8800"
    manifest.write_text(json.dumps(obj))
    recolored = themes.load_page(path, STATIC)
    assert recolored.etag != page.etag and recolored.images == page.images
    Image.new("RGBA", (64, 64), "red").save(folder / "logo.png")
    replaced = themes.load_page(path, STATIC)
    assert replaced.etag != recolored.etag
    assert len(replaced.images.keys() - page.images.keys()) == 1
    (folder / "wordmark.png").unlink()
    assert themes.load_page(path, STATIC) is None and len(page.images) == 3


def test_header_slots(tmp_path):
    path, folder = install(tmp_path)
    static = tmp_path / "static"
    static.mkdir()
    shell = (STATIC / "index.html").read_text(encoding="utf-8")
    index = static / "index.html"
    index.write_text(shell.replace('class="brand"', 'class="brand" data-example="1"'), encoding="utf-8")
    assert b'data-example="1"' in themes.load_page(path, static).body
    index.write_text(shell.replace('rel="icon"', 'rel="other"'), encoding="utf-8")
    assert themes.load_page(path, static) is None
