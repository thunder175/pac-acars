"""Response cache behavior with isolated request and filesystem fixtures."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch

from flask import Flask, g, jsonify, request, session

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import network_stats
import speedup


class CacheTests(unittest.TestCase):
    def setUp(self):
        enabled = patch.dict(os.environ, {"PAC_SPEEDUP": "1"})
        enabled.start()
        self.addCleanup(enabled.stop)
        speedup.invalidate()
        self.addCleanup(speedup.invalidate)
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        directory = temp.name
        self.db = Path(directory) / "logbook.db"
        self.worker = Path(directory) / "mission-worker-status.json"
        self.db.touch()
        self.worker.touch()
        self.version = 1
        self.accounts = {"first": False, "second": True}
        self.build_home = lambda: self.version
        self.app = Flask(__name__)
        self.app.secret_key = "isolated response cache test"
        self.app.testing = True

        @self.app.get(speedup.BOOTSTRAP)
        def bootstrap():
            pilot = principal()
            response = jsonify({"pilot": pilot, "version": self.version})
            mode = request.args.get("mode")
            if mode == "error":
                response.status_code = 503
            elif mode == "partial":
                response.headers["X-PAC-No-Cache"] = "1"
            elif mode == "no-store":
                response.cache_control.no_store = True
            elif mode == "session":
                session["changed"] = True
            return response

        @self.app.get("/api/va/home")
        def home():
            return jsonify(self.build_home())

        @self.app.get("/api/va/board")
        def board():
            return jsonify(self.version)

        @self.app.post("/api/pilot/paystub/seen")
        def set_seen():
            return jsonify(ok=True)

        @self.app.post("/api/settings")
        def preferences():
            g.pac_cache_pilot = principal()["id"]
            return jsonify(ok=True)

        @self.app.post("/other")
        def other():
            self.version += 1
            return jsonify(error="failed after writing"), 409

        def principal():
            pid = session.get("pid")
            if pid not in self.accounts:
                return None
            return {"id": pid, "staff": self.accounts[pid]}

        speedup.init(self.app, principal=principal, database=self.db, mission_status=self.worker)

    def client(self, pid=None):
        client = self.app.test_client()
        if pid:
            with client.session_transaction() as auth:
                auth["pid"] = pid
        return client

    def boot(self, client, mark):
        response = client.get(speedup.BOOTSTRAP)
        self.assertEqual(response.headers.get("X-PAC-Cache"), mark)
        return response.json

    def test_principal_scope_and_current_account_status(self):
        guest, first, second = (self.client(pid) for pid in (None, "first", "second"))
        self.assertIsNone(self.boot(guest, "miss")["pilot"])
        self.assertEqual(self.boot(first, "miss")["pilot"]["id"], "first")
        self.assertTrue(self.boot(second, "miss")["pilot"]["staff"])
        self.assertFalse(self.boot(first, "hit")["pilot"]["staff"])
        self.accounts["second"] = False
        self.assertFalse(self.boot(second, "miss")["pilot"]["staff"])
        del self.accounts["second"]
        self.assertIsNone(self.boot(second, None)["pilot"])
        self.assertIsNone(self.boot(guest, "hit")["pilot"])
        self.assertTrue(guest.get(speedup.BOOTSTRAP).cache_control.no_store)

    def test_personal_writes_leave_other_audiences_warm(self):
        first, second = self.client("first"), self.client("second")
        self.boot(first, "miss")
        self.boot(second, "miss")
        self.assertEqual(self.client().get("/api/va/home").headers["X-PAC-Cache"], "miss")
        for path in ("/api/pilot/paystub/seen", "/api/settings"):
            first.post(path)
            self.boot(first, "miss")
            self.boot(second, "hit")
            self.assertEqual(second.get("/api/va/home").headers["X-PAC-Cache"], "hit")

    def test_failed_unclassified_write_invalidates_even_in_flight(self):
        entered, release = threading.Event(), threading.Event()

        def old_home():
            value = self.version
            entered.set()
            if value == 1 and not release.wait(3):
                raise TimeoutError
            return value

        self.build_home = old_home
        with ThreadPoolExecutor() as pool:
            old = pool.submit(self.client().get, "/api/va/home")
            try:
                self.assertTrue(entered.wait(2))
                self.assertEqual(self.client().post("/other").status_code, 409)
                self.assertEqual(self.client().get("/api/va/home").json, 2)
            finally:
                release.set()
            self.assertEqual(old.result().json, 1)
        current = self.client().get("/api/va/home")
        self.assertEqual(current.json, 2)
        self.assertEqual(current.headers["X-PAC-Cache"], "hit")

    def test_build_coalesces_and_other_keys_proceed(self):
        entered, joined, release = (threading.Event() for _ in range(3))

        def slow_home():
            entered.set()
            if not release.wait(3):
                raise TimeoutError
            return 42

        self.build_home = slow_home
        with ThreadPoolExecutor() as pool:
            owner = pool.submit(self.client().get, "/api/va/home")
            try:
                self.assertTrue(entered.wait(2))
                event = next(iter(speedup._flights.values()))
                original_wait = event.wait

                def waiting(seconds):
                    joined.set()
                    return original_wait(seconds)

                with patch.object(event, "wait", waiting):
                    waiter = pool.submit(self.client("first").get, "/api/va/home")
                    self.assertTrue(joined.wait(2))
                    self.assertEqual(self.client().get("/api/va/board").json, 1)
                    release.set()
                    self.assertEqual(waiter.result().headers["X-PAC-Cache"], "hit")
            finally:
                release.set()
            self.assertEqual(owner.result().headers["X-PAC-Cache"], "miss")

    def test_timeout_uses_uncached_handler(self):
        entered, release = threading.Event(), threading.Event()

        def old_home():
            value = self.version
            entered.set()
            if value == 1 and not release.wait(3):
                raise TimeoutError
            return value

        self.build_home = old_home
        with patch.object(speedup, "WAIT_SECONDS", 0), ThreadPoolExecutor() as pool:
            owner = pool.submit(self.client().get, "/api/va/home")
            try:
                self.assertTrue(entered.wait(2))
                self.version = 2
                fallback = self.client().get("/api/va/home")
                self.assertEqual(fallback.json, 2)
                self.assertNotIn("X-PAC-Cache", fallback.headers)
            finally:
                release.set()
            self.assertEqual(owner.result().json, 1)
        self.assertEqual(self.client().get("/api/va/home").json, 1)

    def test_database_replacement_and_worker_publication(self):
        client = self.client("first")
        self.boot(client, "miss")
        self.assertEqual(client.get("/api/va/home").json, 1)
        self.version = 2
        updated = self.worker.with_suffix(".new")
        updated.write_text('{"state":"success"}')
        updated.replace(self.worker)
        self.assertEqual(self.boot(client, "miss")["version"], 2)
        self.assertEqual(client.get("/api/va/home").json, 1)
        self.version = 3
        updated.touch()
        updated.replace(self.db)
        self.assertEqual(self.boot(client, "miss")["version"], 3)
        self.assertEqual(client.get("/api/va/home").json, 3)

    def test_uncacheable_results_and_bounds(self):
        for mode in ("error", "partial", "no-store", "session"):
            for _ in range(2):
                response = self.client().get(f"{speedup.BOOTSTRAP}?mode={mode}")
                self.assertNotIn("X-PAC-Cache", response.headers)
        self.assertFalse(speedup._store)
        with patch.object(speedup, "MAX_ENTRIES", 2), patch.object(speedup, "MAX_BYTES", 9):
            for index in (1, 2, 3):
                self.client().get(f"/api/va/home?q={index}")
            self.assertEqual(len(speedup._store), 2)
            self.assertEqual(self.client().get("/api/va/home?q=1").headers["X-PAC-Cache"], "miss")
            self.build_home = lambda: "large body"
            self.client().get("/api/va/home?q=oversize")
            self.assertFalse(any(key[2] == b"q=oversize" for key in speedup._store))
        speedup.invalidate()
        self.build_home = lambda: 1
        with patch.object(speedup, "MAX_BYTES", 5):
            for index in (1, 2, 3):
                self.client().get(f"/api/va/home?q={index}")
            self.assertEqual(len(speedup._store), 2)
        long_query = self.client().get("/api/va/home?q=" + "a" * speedup.MAX_QUERY_BYTES)
        self.assertNotIn("X-PAC-Cache", long_query.headers)
        with patch.object(speedup.time, "monotonic", side_effect=(100, 100, 109, 110, 110)):
            browser = self.client("first")
            self.assertEqual(browser.get("/api/va/board").headers["X-PAC-Cache"], "miss")
            self.assertEqual(browser.get("/api/va/board").headers["X-PAC-Cache"], "hit")
            self.assertEqual(browser.get("/api/va/board").headers["X-PAC-Cache"], "miss")

    def test_rollback_omits_hooks(self):
        app = Flask(__name__)
        app.add_url_rule("/api/va/home", view_func=lambda: jsonify(1))
        with patch.dict(os.environ, {"PAC_SPEEDUP": "0"}):
            speedup.init(app)
        self.assertNotIn("X-PAC-Cache", app.test_client().get("/api/va/home").headers)

    def test_public_network_cache_uses_database_identity(self):
        with patch.object(network_stats, "_cache", {"data": None, "at": 0}), \
                patch.object(network_stats, "stats", side_effect=({"total": 1}, {"total": 2})) as stats:
            def db():
                return sqlite3.connect(":memory:")

            self.assertEqual(network_stats.cached(db, {}, revision=1), {"total": 1})
            self.assertEqual(network_stats.cached(db, {}, revision=1), {"total": 1})
            self.assertEqual(network_stats.cached(db, {}, revision=2), {"total": 2})
            self.assertEqual(stats.call_count, 2)


if __name__ == "__main__":
    unittest.main()
