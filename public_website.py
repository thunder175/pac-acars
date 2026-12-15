"""Optional static marketing pages. Never evaluate a site file as a server template."""
from contextlib import ExitStack
import os
from pathlib import Path
import re
import stat

from flask import Response, abort, redirect, request, send_file

_TYPES = {
    ".html": "text/html", ".htm": "text/html", ".css": "text/css",
    ".js": "text/javascript", ".mjs": "text/javascript",
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".webp": "image/webp", ".avif": "image/avif", ".gif": "image/gif",
    ".ico": "image/x-icon", ".svg": "image/svg+xml",
    ".mp4": "video/mp4", ".webm": "video/webm", ".vtt": "text/vtt",
    ".woff": "font/woff", ".woff2": "font/woff2", ".ttf": "font/ttf", ".otf": "font/otf",
}
_HTML_LIMIT = 2 * 1024 * 1024
_TOTAL = re.compile(rb"<!--pac:(pilots|flights|hours|cargo|distance|routes|stations)-->")
_POLICY = ("sandbox allow-scripts; default-src 'none'; script-src 'self' 'unsafe-inline'; "
           "style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; "
           "media-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
# A URL fragment never reaches Flask. Route legacy bookmarks (especially sign-in
# tokens) before running any operator-supplied JavaScript.
_ENTRY = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Welcome</title>
<script>location.replace(location.hash ? "/static/index.html" + location.hash : "/website/")</script>
</head><body><a href="/website/">Airline website</a> · <a href="/static/index.html">Pilot portal</a></body></html>"""


def entry():
    return Response(_ENTRY, mimetype="text/html")


def _open(root, name):
    parts = name.split("/")
    for part in parts:
        if (not re.fullmatch(r"[A-Za-z0-9_@-][A-Za-z0-9_@. +()-]*", part)
                or part.endswith((".", " ")) or re.match(r"(?i)(con|prn|aux|nul|com[0-9]|lpt[0-9]) *(\.|$)", part)):
            raise ValueError("invalid public path")
    # Anchor at the trusted data directory. Recheck themes, package and website
    # too, since an operator can replace files after the process starts.
    base = root.parents[2]
    steps = (*root.relative_to(base).parts, *parts)
    if os.open in os.supports_dir_fd and hasattr(os, "O_NOFOLLOW"):
        with ExitStack() as stack:
            parent = os.open(base, os.O_RDONLY | os.O_DIRECTORY)
            stack.callback(os.close, parent)
            for part in steps[:-1]:
                parent = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
                stack.callback(os.close, parent)
            fd = os.open(steps[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                os.close(fd)
                raise ValueError("invalid public file")
            stream = os.fdopen(fd, "rb")
    else:
        path = base
        for part in steps:
            path /= part
            info = path.lstat()
            if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise ValueError("linked public path")
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("invalid public file")
        stream = path.open("rb")
    info = os.fstat(stream.fileno())
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        stream.close()
        raise ValueError("invalid public file")
    return stream, info


def _html(stream):
    body = stream.read(_HTML_LIMIT + 1)
    if len(body) > _HTML_LIMIT or not re.search(rb"<html(?:\s|>)", body, re.I):
        raise ValueError("invalid public page")
    body.decode("utf-8")
    return body


def available(root):
    try:
        stream, _ = _open(root, "index.html")
        with stream:
            _html(stream)
        return True
    except (OSError, ValueError):
        return False


def serve(root, name, totals):
    if not name or name.endswith("/"):
        name += "index.html"
    mime = _TYPES.get(Path(name).suffix.lower())
    if not mime:
        abort(404)
    try:
        stream, info = _open(root, name)
        if mime == "text/html":
            with stream:
                body = _html(stream)
    except (OSError, ValueError):
        if name == "index.html":
            return redirect("/static/index.html")
        abort(404)

    if mime == "text/html":
        if _TOTAL.search(body):
            numbers = totals()
            body = _TOTAL.sub(lambda match: str(numbers[match[1].decode()]).encode("ascii"), body)
        response = Response(body, mimetype=mime)
        response.add_etag()
        response.make_conditional(request)
        response.headers["Content-Security-Policy"] = _POLICY
    else:
        # Stream the already checked descriptor, including byte ranges for video.
        try:
            response = send_file(stream, mimetype=mime, conditional=False, etag=False)
            response.content_length = info.st_size
            response.set_etag(f"{info.st_ino}-{info.st_mtime_ns}-{info.st_size}")
            response.make_conditional(request, accept_ranges=True, complete_length=info.st_size)
        except Exception:
            stream.close()
            raise
        response.headers["Content-Security-Policy"] = "sandbox; default-src 'none'"
        # Opaque origins need anonymous CORS for local fonts and JS modules.
        response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Cache-Control"] = "no-cache"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response
