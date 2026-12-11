"""Short-lived website response snapshots and versioned asset cache headers."""
from collections import Counter, OrderedDict
import os
from pathlib import Path
import threading
import time

from flask import g, request, session

BOOTSTRAP = "/api/bootstrap"
# These handlers publish the same representation to all visitors. Keep the
# caller's freshness limit even when the body is shared.
SHARED = frozenset(("/api/va/home", "/api/va/board"))
CACHED = SHARED | {BOOTSTRAP}
# These handlers don't change the three representations cached here.
LIVE = {
    "/api/acars/app/live", "/api/acars/app/checkpoint", "/api/acars/app/sayintentions",
    "/api/plan/scheduled-demand", "/api/usage", "/api/auth/login", "/api/auth/logout",
}
PILOT_MUTATIONS = {"/api/pilot/paystub/seen", "/api/ofp/watch"}
TTL_GUEST, TTL_PILOT = 60, 10
MAX_ENTRIES = 500
MAX_BYTES = 32 * 1024 * 1024
MAX_QUERY_BYTES = 512
MAX_WAITERS = 4
WAIT_SECONDS = .25

_store = OrderedDict()
_flights = {}
_lock = threading.Lock()
_metrics = Counter()
_waiters = 0
_next_sweep = 0


def _file_revision(path, *, content=False):
    if path is None:
        return None
    try:
        stat = path.stat()
    except FileNotFoundError:
        return None
    return (stat.st_dev, stat.st_ino, stat.st_mtime_ns) if content else (stat.st_dev, stat.st_ino)


def _prune(now):
    for key, (created, _) in list(_store.items()):
        ttl = TTL_PILOT if key[1] else TTL_GUEST
        if now - created >= ttl:
            del _store[key]


def _hit(key, ttl, now):
    entry = _store.get(key)
    if entry is None or now - entry[0] >= ttl:
        return None
    _store.move_to_end(key)
    _metrics["hits"] += 1
    return entry[1]


def _save(key, body, now):
    if len(body) > MAX_BYTES:
        return False
    _prune(now)
    _store.pop(key, None)
    retained = sum(len(data) for _, data in _store.values())
    while len(_store) >= MAX_ENTRIES or retained + len(body) > MAX_BYTES:
        _, (_, data) = _store.popitem(last=False)
        retained -= len(data)
    _store[key] = (now, body)
    return True


def invalidate(pilot=None):
    """Discard snapshots and publication rights in the affected scope."""
    with _lock:
        if pilot is None:
            _metrics["global_invalidations"] += 1
            _store.clear()
            pending = list(_flights.values())
            _flights.clear()
        else:
            _metrics["pilot_invalidations"] += 1
            for key in list(_store):
                if key[1] == pilot:
                    del _store[key]
            pending = [_flights.pop(key) for key in list(_flights) if key[1] == pilot]
        for event in pending:
            event.set()


def cache_metrics():
    """Process-local diagnostics for tests and profiling."""
    with _lock:
        return dict(_metrics)


def init(app, bootstrap_stamp=None, *, principal=None, database=None, mission_status=None):
    if os.environ.get("PAC_SPEEDUP", "1") == "0":
        print("  speedup: off (PAC_SPEEDUP=0)")
        return
    database = Path(database) if database else None
    mission_status = Path(mission_status) if mission_status else None

    def data_revision(path):
        return (_file_revision(database),
                _file_revision(mission_status, content=True) if path == BOOTSTRAP else None)

    def cached_response(body):
        resp = app.response_class(body, mimetype="application/json")
        resp.headers["X-PAC-Cache"] = "hit"
        return resp

    @app.before_request
    def _speedup_hit():
        global _waiters, _next_sweep
        path = request.path
        if (request.method != "GET" or path not in CACHED or "Authorization" in request.headers
                or len(request.query_string) > MAX_QUERY_BYTES):
            return None

        try:
            revision = data_revision(path)
        except OSError:
            return None
        had_session = bool(session.get("pid"))
        verified = principal() if path == BOOTSTRAP and principal else None
        if path == BOOTSTRAP and had_session and not verified:
            return None
        pid = verified["id"] if verified else None
        ttl = TTL_PILOT if had_session else TTL_GUEST
        stamp = bootstrap_stamp() if pid and bootstrap_stamp else None
        key = (path, pid, request.query_string, revision, bool(verified and verified.get("staff")), stamp)
        now = time.monotonic()
        with _lock:
            if now >= _next_sweep:
                _prune(now)
                _next_sweep = now + TTL_PILOT
            hit = _hit(key, ttl, now)
            if hit is not None:
                return cached_response(hit)
            pending = _flights.get(key)
            if pending is None and len(_flights) < MAX_ENTRIES:
                event = threading.Event()
                _flights[key] = event
                g.pac_cache_build = (key, event)
                _metrics["builds"] += 1
                return None
            if pending is None or path not in SHARED or _waiters >= MAX_WAITERS:
                _metrics["uncached_misses"] += 1
                return None
            _waiters += 1
        try:
            pending.wait(WAIT_SECONDS)
        finally:
            with _lock:
                _waiters -= 1
        try:
            same_revision = revision == data_revision(path)
        except OSError:
            same_revision = False
        with _lock:
            hit = _hit(key, ttl, time.monotonic()) if same_revision else None
            if hit is not None:
                _metrics["coalesced"] += 1
                return cached_response(hit)
            _metrics["uncached_misses"] += 1
        # A timed-out or invalidated follower may compute normally. Only the
        # elected builder can publish into the cache.
        return None

    def finish(response=None):
        build = g.pop("pac_cache_build", None)
        if not build:
            return
        key, event = build
        try:
            eligible = (
                response is not None and response.status_code == 200
                and response.mimetype == "application/json" and not session.modified
                and "Set-Cookie" not in response.headers
                and not response.headers.get("X-PAC-No-Cache")
                and not response.cache_control.no_store
            )
            if eligible:
                try:
                    eligible = key[3] == data_revision(key[0])
                except OSError:
                    eligible = False
            with _lock:
                if _flights.get(key) is event:
                    del _flights[key]
                    if eligible and _save(key, response.get_data(), time.monotonic()):
                        response.headers["X-PAC-Cache"] = "miss"
        finally:
            event.set()

    @app.teardown_request
    def _speedup_teardown(error):
        finish()

    @app.after_request
    def _speedup_store(resp):
        path = request.path
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            rule = request.url_rule.rule if request.url_rule else None
            pilot = getattr(g, "pac_cache_pilot", None)
            if pilot:
                invalidate(pilot)
            elif request.method == "POST" and rule in PILOT_MUTATIONS:
                verified = principal() if principal else None
                if verified:
                    invalidate(verified["id"])
            elif request.method != "POST" or rule not in LIVE:
                # Status alone says nothing about whether a handler wrote.
                invalidate()
        finish(resp)
        if path == BOOTSTRAP:
            resp.cache_control.private = True
            resp.cache_control.no_store = True
        # browser caching for files that don't change under the same address
        if request.method == "GET" and resp.status_code == 200 and "max-age" not in resp.headers.get("Cache-Control", ""):
            ext = path.rsplit(".", 1)[-1].lower() if "." in path else ""
            if path.startswith("/static/") and ext in ("woff2", "woff", "ttf"):
                resp.headers["Cache-Control"] = "public, max-age=2592000"            # fonts: 30 days
            elif path.startswith("/media/image") and "v=" in request.query_string.decode(errors="ignore"):
                resp.headers["Cache-Control"] = "public, max-age=2592000"            # resized photo, versioned address
            elif path.startswith("/media/image") or (path.startswith("/static/") and ext in ("png", "jpg", "jpeg", "webp", "svg", "gif")):
                resp.headers["Cache-Control"] = "public, max-age=86400"              # other images: a day
            elif path.startswith("/static/") and ext in ("css", "js") and request.args.get("v") \
                    and resp.headers.get("Cache-Control") != "no-cache":
                resp.headers["Cache-Control"] = "public, max-age=2592000"            # versioned css/js
        return resp

    print("  speedup: on (short-lived response and browser asset caches)")
