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


def add_artwork(folder):
    """Small, distinct synthetic images for calendar and browser checks."""
    manifest = folder / "theme.json"
    obj = json.loads(manifest.read_bytes())
    obj["assets"] = {"logo": "Company Mark.PNG", "ill-ramp-night": "Ramp.JPG",
                     "fleet-B77F": "Freighter.webp", "ill-hangar-777f": "Freighter.webp"}
    obj["seasonal"] = {"12": {"wordmark": "Winter.png", "ill-ramp-night": "Snow.jpeg",
                              "favicon": "missing.webp"}}
    manifest.write_text(json.dumps(obj))
    (folder / "logo.png").rename(folder / "Company Mark.PNG")
    exif = Image.Exif()
    exif[270] = "private"
    for name, color in [("Ramp.JPG", "gold"), ("Freighter.webp", "teal"),
                        ("Winter.png", "white"), ("Snow.jpeg", "blue")]:
        Image.new("RGB", (80, 45), color).save(folder / name, exif=exif.tobytes())


def test_seasonal_artwork(tmp_path):
    from datetime import date
    from io import BytesIO

    path, folder = install(tmp_path)
    add_artwork(folder)
    page = themes.load_page(path, STATIC)
    winter = page.for_date(date(2026, 12, 1))
    assert page.for_date(date(2026, 11, 30)) is page
    assert winter is page.for_date(date(2026, 12, 31))
    assert page.for_date(date(2027, 1, 1)) is page
    assert winter.etag != page.etag
    assert len(page.images) == 7 and winter.images is page.images
    assert b"Snow.jpeg" not in winter.body and b"Company Mark" not in page.body
    for data in page.images.values():
        with Image.open(BytesIO(data)) as image:
            assert image.format == "PNG" and not image.getexif()
            assert b"private" not in data
    (folder / "Snow.jpeg").write_bytes(b"broken")
    (folder / "Winter.png").unlink()
    fallback = themes.load_page(path, STATIC)
    assert fallback.for_date(date(2026, 12, 15)).body == page.body
    (folder / "Freighter.webp").unlink()
    assert b"fleet-B77F" not in themes.load_page(path, STATIC).body


def test_asset_boundaries(tmp_path, monkeypatch):
    path, folder = install(tmp_path)
    manifest = folder / "theme.json"
    obj = json.loads(manifest.read_bytes())

    def load(**fields):
        manifest.write_text(json.dumps({**obj, **fields}))
        return themes.load_page(path, STATIC)

    for bad in ("../x.png", "/tmp/x.png", "sub/x.jpg", r"..\x.png", "C:x.jpg", "https://x/x.jpg",
                "a.png\x00.jpg", ".hidden.png", "CON.jpg", "x.svg", "x.js", "x.webp?v=1", 1, None):
        assert load(assets={"logo": bad}) is None, bad
    for bad in (None, [], {"script": "x.png"}, {"fleet-not-a-type": "x.png"}):
        assert load(assets=bad) is None
    for bad in ([], {"00": {}}, {"13": {}}, {"1": {}}, {"12": {"favicon": "../x.png"}}):
        assert load(seasonal=bad) is None
    for bad in (b"<svg/>", (folder / "logo.png").read_bytes(), b"A" * 1048577):
        (folder / "fake.jpg").write_bytes(bad)
        assert load(assets={"logo": "fake.jpg"}) is None
    Image.new("RGB", (32, 32)).save(folder / "moving.webp", save_all=True,
                                  append_images=[Image.new("RGB", (32, 32), "red")])
    assert load(assets={"wordmark": "moving.webp"}) is None
    if os.name != "nt":
        (folder / "linked.png").symlink_to(FIXTURE / "logo.png")
        assert load(assets={"logo": "linked.png"}) is None
        assert b"ill-hq-dusk" not in load(assets={"ill-hq-dusk": "linked.png"}).body
    monkeypatch.setattr(themes, "_SNAPSHOT_LIMIT", 1)
    assert load(assets={"wordmark": "logo.png"}) is None


def test_wordmark_width(tmp_path):
    selector, folder = install(tmp_path)
    path = folder / "theme.json"
    base = json.loads(path.read_text())
    for width in (True, 63, 321, "120px", "url(x)"):
        path.write_text(json.dumps(dict(base, wordmarkWidth=width)))
        assert themes.load_page(selector, STATIC) is None
    for width in (64, 320):
        path.write_text(json.dumps(dict(base, wordmarkWidth=width)))
        assert themes.load_page(selector, STATIC) is not None
