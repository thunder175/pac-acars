"""Optional, installation-owned website labels and theme packages. The unmodified static shell is the PAC default."""
from dataclasses import dataclass, field
from hashlib import sha256
from html import escape
from io import BytesIO
import json
import logging
from pathlib import Path
import re
import stat


_LIMIT = 32 * 1024
_FIELDS = {"schemaVersion", "presentationApi", "revision", "id", "displayName", "metaTitle"}
_ASSETS = ("pac-logo.png", "pac-wordmark-white.png", "pac-wordmark-red.png", "favicon.png", "pac-share.jpg")


@dataclass(frozen=True)
class Identity:
    revision: int
    name: str
    title: str


def _unique(pairs):
    values = dict(pairs)
    if len(values) != len(pairs):
        raise ValueError("duplicate property")
    return values


def _label(text, limit):
    if not isinstance(text, str) or not 1 <= len(text) <= limit or text != text.strip():
        raise ValueError("invalid label")
    if (not text.isprintable()
            or any(c in text for c in "<>") or "pac-test-banner" in text
            or re.search(r"://|^(?:javascript|data):|^//", text, re.I)):
        raise ValueError("expected plain display text")
    return text


def _json(raw: bytes):
    if len(raw) > _LIMIT:
        raise ValueError("oversized manifest")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)


def parse(raw: bytes) -> Identity:
    return _identity(_json(raw))


def _identity(values):
    if not isinstance(values, dict) or values.keys() != _FIELDS:
        raise ValueError("unexpected manifest fields")
    for field in ("schemaVersion", "presentationApi", "revision"):
        if type(values[field]) is not int:
            raise ValueError("expected integer")
    if values["schemaVersion"] != 1 or values["presentationApi"] != 1 or not 1 <= values["revision"] <= 2147483647:
        raise ValueError("unsupported version")
    key = values["id"]
    if not isinstance(key, str) or not re.fullmatch("[a-z][a-z0-9-]{0,31}", key) or key in ("pac", "pac-default"):
        raise ValueError("invalid identity id")
    return Identity(values["revision"], _label(values["displayName"], 64), _label(values["metaTitle"], 110))


# A package may only customize the first four rows of docs/semantic-tokens.md.
_COLORS = {"--brand", "--brand-wash", "--action", "--action-hover", "--action-wash",
           "--nav-active", "--nav-active-bg", "--nav-menu-active", "--nav-menu-wash"}
_IMAGE_LIMIT = 1024 * 1024


@dataclass(frozen=True)
class Package:
    identity: Identity
    css: str
    urls: dict
    images: dict


def _directory(path):
    info = path.lstat()
    return stat.S_ISDIR(info.st_mode) and not (getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def discover(root: Path):
    """Only direct, real directories. Never construct paths from a selector."""
    if not _directory(root):
        raise ValueError("invalid theme root")
    packages = {}
    for folder in root.iterdir():
        if not re.fullmatch("[a-z][a-z0-9-]{0,31}", folder.name) or folder.name in ("pac", "pac-default"):
            continue
        try:
            if _directory(folder) and stat.S_ISREG((folder / "theme.json").lstat().st_mode):
                packages[folder.name] = folder
        except OSError:
            continue  # Unreadable siblings cannot disable the selected package.
    return packages


def _read(path, limit):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= limit:
        raise ValueError("invalid package file")
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) != info.st_size:
        raise ValueError("unstable package file")
    return data


def _png(path):
    # Decode and re-encode to strip metadata, extra payloads and animation.
    from PIL import Image

    raw = _read(path, _IMAGE_LIMIT)
    try:
        with Image.open(BytesIO(raw), formats=["PNG"]) as image:
            if max(image.size) > 2048 or image.width * image.height > 1048576 or image.is_animated:
                raise ValueError("invalid image dimensions or frames")
            image.verify()
        with Image.open(BytesIO(raw), formats=["PNG"]) as image:
            pixels = image.convert("RGBA")
            pixels.info.clear()
            output = BytesIO()
            pixels.save(output, "PNG")
            return output.getvalue()
    except Exception as exc:
        # PNG decoders can also raise struct, zlib and palette errors. An
        # optional corrupt asset must never prevent the worker from starting.
        raise ValueError("invalid image") from exc


def _palette(colors):
    if not isinstance(colors, dict) or not colors or not colors.keys() <= _COLORS:
        raise ValueError("invalid palette")
    for color in colors.values():
        if not isinstance(color, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?", color):
            raise ValueError("invalid color")
    return ";".join(f"{key}:{colors[key]}" for key in sorted(colors))


def _package(root, key):
    folders = discover(root)
    if not isinstance(key, str) or key not in folders:
        raise ValueError("unknown package")
    folder = folders[key]
    manifest = _json(_read(folder / "theme.json", _LIMIT))
    if not isinstance(manifest, dict) or manifest.get("id") != key:
        raise ValueError("wrong package")
    css = ":root{" + _palette(manifest.pop("palette", None)) + "}"
    if "darkPalette" in manifest:
        css += 'html[data-theme="dark"]{' + _palette(manifest.pop("darkPalette")) + "}"
    identity = _identity(manifest)
    images, urls = {}, {}
    for role in ("logo", "wordmark", "favicon"):
        data = _png(folder / (role + ".png"))
        digest = sha256(data).hexdigest()
        images[digest] = data
        urls[role] = f"/theme-assets/{digest}.png"
    return Package(identity, css, urls, images)


def resolve(path: Path, static: Path):
    """Read once at startup. None keeps both PAC entry points on their normal static path."""
    try:
        try:
            values = _json(_read(path, _LIMIT))
        except FileNotFoundError:
            return None
        if isinstance(values, dict) and values.keys() == {"theme"}:
            return _package(path.parent / "themes", values["theme"])
        identity = _identity(values)
        for name in _ASSETS:
            asset = (static / name).lstat()
            if not stat.S_ISREG(asset.st_mode) or not asset.st_size:
                raise ValueError("unavailable bundled image")
        return identity
    except (ValueError, OSError, RecursionError):
        logging.getLogger(__name__).warning("Display identity unavailable. Using the bundled PAC page.")
        return None


def _render(source: str, identity: Identity, package=None) -> bytes:
    """Replace only reviewed, unambiguous slots. Preserve all surrounding source bytes."""
    title = "<title>Pagani Air Cargo · Virtual Cargo Airline for MSFS &amp; X-Plane</title>"
    site = '<meta property="og:site_name" content="Pagani Air Cargo">'
    # Keep the PAC document directly servable. Use the brand link and named
    # attributes as slots, independent of adjacent text, inline styles and layout.
    brands = re.findall(r'<a\b[^>]*class="brand"[^>]*>.*?</a>', source, re.S)
    if len(brands) != 1:
        raise ValueError("ambiguous header")
    brand = brands[0]
    for slot in (title, site, brand):
        if source.count(slot) != 1:
            raise ValueError("ambiguous shell slot")
    if len(re.findall(r"<title\b", source)) != 1 or source.count('property="og:site_name"') != 1:
        raise ValueError("ambiguous metadata")
    for attr in ('aria-label="Pagani Air Cargo home"', 'alt="Pagani Air Cargo"',
                 'src="/static/pac-wordmark-white.png"'):
        if brand.count(attr) != 1:
            raise ValueError("missing header attribute")

    if len(re.findall(r"<script\b[^>]*application/ld\+json", source, re.I)) != 1:
        raise ValueError("ambiguous structured data")
    match = re.search(r'<script type="application/ld\+json">([^<]+)</script>', source)
    if not match:
        raise ValueError("unexpected structured data")
    org = json.loads(match[1], object_pairs_hook=_unique)
    if not isinstance(org, dict) or org.get("@type") != "Organization" or org.get("name") != "Pagani Air Cargo":
        raise ValueError("unexpected organization")
    org["name"] = identity.name
    if package:
        org["logo"] = package.urls["logo"]
        org.pop("alternateName", None)
    encoded = json.dumps(org, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    encoded = encoded.replace("&", r"\u0026").replace("<", r"\u003c").replace(">", r"\u003e")
    page = source[:match.start(1)] + encoded + source[match.end(1):]
    name = escape(identity.name)
    page = page.replace(title, f"<title>{escape(identity.title)}</title>", 1)
    page = page.replace(site, f'<meta property="og:site_name" content="{name}">', 1)
    header = brand.replace('aria-label="Pagani Air Cargo home"', f'aria-label="{name} home"')
    header = header.replace('alt="Pagani Air Cargo"', f'alt="{name}"')
    if package:
        urls = package.urls
        header = header.replace('src="/static/pac-wordmark-white.png"', f'src="{urls["wordmark"]}"')
        header = header.replace('class="brand"', f'class="brand" data-logo="{urls["logo"]}"', 1)
        icon = '<link rel="icon" href="/static/favicon.png">'
        if page.count(icon) != 1 or page.count("</head>") != 1:
            raise ValueError("missing theme slot")
        page = page.replace(icon, f'<link rel="icon" href="{urls["favicon"]}">')
        style = package.css + '.pac-stand .pac-logo{background-image:url(' + urls["wordmark"] + ')}'
        page = page.replace("</head>", f"<style>{style}</style>\n</head>")
    return page.replace(brand, header, 1).encode("utf-8")


@dataclass(frozen=True)
class Page:
    body: bytes
    etag: str
    images: dict = field(default_factory=dict)


def load_page(path: Path, static: Path):
    """One immutable snapshot per worker. Never read a viewer's preferences or session."""
    selected = resolve(path, static)
    if selected is None:
        return None
    try:
        source = (static / "index.html").read_bytes()
        package = selected if isinstance(selected, Package) else None
        identity = package.identity if package else selected
        body = _render(source.decode("utf-8"), identity, package)
        key = sha256(source + str(identity.revision).encode() + body).hexdigest()
        return Page(body, key, package.images if package else {})
    except (ValueError, OSError, RecursionError):
        logging.getLogger(__name__).warning("Incompatible display identity shell. Using the bundled PAC page.")
        return None
