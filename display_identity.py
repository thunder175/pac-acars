"""Optional, installation-owned website labels and theme packages. The unmodified static shell is the PAC default."""
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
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
           "--nav-active", "--nav-active-bg", "--nav-menu-active", "--nav-menu-wash",
           "--header-bg", "--header-fg", "--accent-text", "--outline-fg", "--outline-border", "--outline-surface",
           "--selection", "--selection-wash", "--interaction", "--interaction-wash", "--decor-progress"}
_IMAGE_LIMIT = 1024 * 1024
_SNAPSHOT_LIMIT = 64 * _IMAGE_LIMIT
_DEFAULT_FILES = {slot: slot + ".png" for slot in ("logo", "wordmark", "favicon")}
_SLOTS = set(_DEFAULT_FILES) | {
    "ill-ramp-night", "ill-briefing-room", "ill-hq-dusk", "ill-main-deck-pac",
    "ill-767-main-deck-loading", "ill-hangar-777f", "ill-ake-lower-hold",
} | {"fleet-" + code for code in (
    "A306F", "A332F", "B722F", "B732F", "B733F", "B738F", "B742F",
    "B744F", "B748F", "B752F", "B763F", "B77F", "MD11F",
)}
_FORMATS = {".png": "PNG", ".webp": "WEBP", ".jpg": "JPEG", ".jpeg": "JPEG"}


@dataclass(frozen=True)
class Package:
    identity: Identity
    css: str
    urls: dict
    images: dict
    seasonal: dict
    website: Path | None = None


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


def _image(path):
    # Enforce extension/decoder agreement and emit only a single sanitized PNG.
    from PIL import Image, ImageOps

    formats = [_FORMATS[path.suffix.lower()]]

    raw = _read(path, _IMAGE_LIMIT)
    try:
        with Image.open(BytesIO(raw), formats=formats) as image:
            if max(image.size) > 2048 or image.width * image.height > 1048576 or getattr(image, "n_frames", 1) != 1:
                raise ValueError("invalid image dimensions or frames")
            image.verify()
        with Image.open(BytesIO(raw), formats=formats) as image:
            pixels = ImageOps.exif_transpose(image).convert("RGBA")
            pixels.info.clear()
            output = BytesIO()
            pixels.save(output, "PNG")
            return output.getvalue()
    except Exception as exc:
        # Image decoders can also raise struct, zlib and palette errors. An
        # optional corrupt asset must never prevent the worker from starting.
        raise ValueError("invalid image") from exc


def _palette(colors):
    if not isinstance(colors, dict) or not colors or not colors.keys() <= _COLORS:
        raise ValueError("invalid palette")
    for color in colors.values():
        if not isinstance(color, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?", color):
            raise ValueError("invalid color")
    declarations = [f"{key}:{colors[key]}" for key in sorted(colors)]
    if "--selection-wash" in colors:
        declarations.append("--selection-wash-local:" + colors["--selection-wash"])
    if "--action" in colors:
        declarations.append("--theme-action:" + colors["--action"])
    return ";".join(declarations)


def _files(mapping):
    if not isinstance(mapping, dict) or not mapping.keys() <= _SLOTS:
        raise ValueError("invalid artwork slots")
    for filename in mapping.values():
        if (not isinstance(filename, str)
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _.-]{0,119}\.[A-Za-z]+", filename)
                or Path(filename).suffix.lower() not in _FORMATS
                or re.match(r"(?i)(con|prn|aux|nul|com[0-9]|lpt[0-9]) *\.", filename)):
            raise ValueError("invalid artwork filename")
    return mapping


def _artwork(folder, files, seasonal):
    if not isinstance(seasonal, dict) or any(not re.fullmatch(r"0[1-9]|1[0-2]", m) for m in seasonal):
        raise ValueError("invalid calendar month")
    standard = {**_DEFAULT_FILES, **_files(files)}
    months = {int(month): _files(mapping) for month, mapping in seasonal.items()}
    images, cache = {}, {}

    def load(mapping, required=False):
        urls = {}
        for slot, filename in mapping.items():
            if filename not in cache:
                try:
                    data = _image(folder / filename)
                except (OSError, ValueError):
                    logging.getLogger(__name__).warning("Unavailable theme image for %s", slot)
                    cache[filename] = None
                else:
                    digest = sha256(data).hexdigest()
                    images[digest] = data
                    if sum(map(len, images.values())) > _SNAPSHOT_LIMIT:
                        raise ValueError("oversized artwork snapshot")
                    cache[filename] = f"/theme-assets/{digest}.png"
            if cache[filename]:
                urls[slot] = cache[filename]
            elif required and slot in _DEFAULT_FILES:
                raise ValueError("missing required artwork")
        return urls

    urls = load(standard, required=True)
    overrides = {month: load(mapping) for month, mapping in months.items()}
    return urls, images, overrides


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
    if "wordmarkWidth" in manifest:
        width = manifest.pop("wordmarkWidth")
        if type(width) is not int or not 64 <= width <= 320:
            raise ValueError("invalid wordmark width")
        css += (f"html body>header.pac-nav-v2 a.brand img{{width:{width}px;height:auto;"
                "max-width:min(100%,36vw);max-height:48px;object-fit:contain;object-position:left center}")
    files = manifest.pop("assets", {})
    seasonal = manifest.pop("seasonal", {})
    public = manifest.pop("publicWebsite", False)
    identity = _identity(manifest)
    urls, images, overrides = _artwork(folder, files, seasonal)
    website = None
    if public is True:
        from public_website import available

        if available(folder / "website"):
            website = folder / "website"
    if public is not False and website is None:
        logging.getLogger(__name__).warning("Public website unavailable. Keeping the application home page.")
    return Package(identity, css, urls, images, overrides, website)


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
        if identity.name != "Pagani Air Cargo":
            page = page.replace(">PAC Academy</button>", ">Flight academy</button>")
        urls = package.urls
        header = header.replace('src="/static/pac-wordmark-white.png"', f'src="{urls["wordmark"]}"')
        header = header.replace('class="brand"', f'class="brand" data-logo="{urls["logo"]}"', 1)
        if package.website:
            header = header.replace('class="brand"', 'class="brand" data-public-website', 1)
        artwork = {slot: url for slot, url in urls.items() if slot not in _DEFAULT_FILES}
        if artwork:
            encoded = escape(json.dumps(artwork, sort_keys=True, separators=(",", ":")))
            header = header.replace('class="brand"', f'class="brand" data-artwork="{encoded}"', 1)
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
    seasonal: dict = field(default_factory=dict)
    website: Path | None = None

    def for_date(self, today=None):
        if not self.seasonal:
            return self
        return self.seasonal.get((today or datetime.now(timezone.utc)).month, self)


def load_page(path: Path, static: Path):
    """One immutable snapshot per worker. Never read a viewer's preferences or session."""
    selected = resolve(path, static)
    if selected is None:
        return None
    try:
        source = (static / "index.html").read_bytes()
        package = selected if isinstance(selected, Package) else None
        identity = package.identity if package else selected

        def snapshot(active):
            body = _render(source.decode("utf-8"), identity, active)
            key = sha256(source + str(identity.revision).encode() + body).hexdigest()
            return Page(body, key, active.images if active else {}, website=active.website if active else None)

        standard = snapshot(package)
        if not package or not package.seasonal:
            return standard
        # Keep every validated digest available for older tabs across the change.
        months = {month: snapshot(replace(package, urls={**package.urls, **urls}))
                  for month, urls in package.seasonal.items() if urls}
        return replace(standard, seasonal=months)
    except (ValueError, OSError, RecursionError):
        logging.getLogger(__name__).warning("Incompatible display identity shell. Using the bundled PAC page.")
        return None
