"""Communications Center requests against real PAC auth, isolated SQLite and mocked Hoppie."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
from threading import Event
import time
import unittest
from unittest.mock import patch
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import hoppie
import staff_hoppie


class CenterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = cls.enterClassContext(tempfile.TemporaryDirectory())
        shutil.copy2(ROOT / "data" / "runways.json", data)
        cls.enterClassContext(patch.dict(os.environ, {"PAC_DATA_DIR": data, "PAC_STAGING": "1"}))
        import app
        cls.A = app
        cls.template = Path(data) / "template.db"
        with closing(app.db()) as con, closing(sqlite3.connect(cls.template)) as copy:
            con.backup(copy)

    def setUp(self):
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        db_path = self.data / "logbook.db"
        shutil.copy2(self.template, db_path)
        A = self.A
        self.enterContext(patch.object(A, "DB_PATH", db_path))
        self.enterContext(patch.object(A, "DATA", self.data))
        self.enterContext(patch.object(A, "_MIGRATED", {}))
        self.enterContext(patch.object(hoppie, "logon", return_value="FIXTURECODE"))
        self.send = self.enterContext(patch.object(hoppie, "send", return_value=None))
        self.poll = self.enterContext(patch.object(hoppie, "poll", return_value=[]))
        self.staging = self.enterContext(patch("site_mode.staging", return_value=False))
        with closing(A.db()) as con, con:
            import company
            company.migrate(con)
            con.execute("UPDATE pilots SET staff=1,password_hash='fixture' WHERE id='PAC0001'")
            con.executemany("INSERT INTO pilots(id,name,status,password_hash) VALUES (?,?,'Active','fixture')",
                            [("PAC0002", "Ordinary pilot"), ("PAC0003", "Operations Director")])
            company.assign(con, "PAC0003", "dir_ops", "Test scope")
        self.client, self.csrf = self.login()

    def login(self, pid="PAC0001"):
        c = self.A.app.test_client()
        if pid:
            with c.session_transaction() as session:
                session["pid"] = pid
        r = c.get("/api/staff/hoppie/stations")
        return c, (r.json or {}).get("csrf_token")

    def post(self, route, payload, *, client=None, csrf=None):
        return (client or self.client).post("/api/staff/hoppie/" + route, json=payload,
                                          headers={"X-Hoppie-CSRF": csrf or self.csrf})

    def read(self, **filters):
        r = self.client.get("/api/staff/hoppie/audit", query_string=filters)
        self.assertEqual(r.status_code, 200, r.json)
        self.assertIn("no-store", r.headers["Cache-Control"])
        return r.json

    def rows(self, sql, args=()):
        with closing(self.A.db()) as con:
            return [dict(r) for r in con.execute(sql, args)]

    def update(self, sql, args=()):
        with closing(self.A.db()) as con, con:
            con.execute(sql, args)

    def batch(self, messages, *, station="PACLD", bindings=None):
        self.A._hoppie_store_batch(messages, time.time(), bindings or {}, "FIXTURECODE", station)

    def packet(self, **changes):
        return dict(station="PACLD", recipient="PGI402", message="CONTACT DISPATCH ON ARRIVAL.",
                    request_id=uuid4().hex, confirmed=True) | changes

    def test_routes_require_full_staff_csrf_and_json(self):
        import auth

        for pid, expected in ((None, 401), ("PAC0002", 403), ("PAC0003", 403)):
            c, token = self.login(pid)
            self.assertIsNone(token)
            for endpoint in ("audit", "stations"):
                self.assertEqual(c.get("/api/staff/hoppie/" + endpoint).status_code, expected)
            for endpoint in ("send", "review", "stations/PACOPS"):
                self.assertEqual(c.post("/api/staff/hoppie/" + endpoint, json={}).status_code, expected)
        self.assertIsNotNone(self.csrf)
        with closing(self.A.db()) as con, con:
            con.execute("INSERT INTO api_keys(key_hash,pilot_id) VALUES (?,'PAC0001')", (auth._hash_token("test-bearer"),))
        bearer = self.A.app.test_client().get("/api/staff/hoppie/audit", headers={"Authorization": "Bearer test-bearer"})
        self.assertEqual(bearer.status_code, 403)
        self.assertEqual(self.client.post("/api/staff/hoppie/send", json=self.packet()).status_code, 403)
        self.assertEqual(self.client.post("/api/staff/hoppie/send", json=self.packet(),
                         headers={"X-Hoppie-CSRF": self.csrf, "Sec-Fetch-Site": "cross-site"}).status_code, 403)
        self.assertEqual(self.post("send", {"message": "A" * 8200}).status_code, 413)
        self.send.assert_not_called()

    def test_parallel_refresh_tokens_share_only_the_signed_in_session(self):
        with self.client.session_transaction() as session:
            session["hoppie_csrf_scope"] = "fixture-session-one"
        first = self.client.get("/api/staff/hoppie/stations").json["csrf_token"]
        with patch.object(time, "time", return_value=time.time() + 5):
            second = self.client.get("/api/staff/hoppie/stations").json["csrf_token"]
            self.assertNotEqual(first, second)
            for token in (first, second):
                self.assertEqual(self.post("stations/PACOPS", {"enabled": False}, csrf=token).status_code, 200)
        with self.client.session_transaction() as session:
            session["hoppie_csrf_scope"] = "fixture-session-two"
        self.assertEqual(self.post("stations/PACOPS", {"enabled": False}, csrf=first).status_code, 403)

    def test_local_audit_filters_and_legacy_shapes(self):
        self.batch([("PGI402", "telex", "FIRST"), ("PGI403", "telex", "NEXT")], station="PACOPS",
                   bindings={"PGI402": [("PAC0001", 50, True)]})
        self.batch([("PGI402", "telex", "SECOND"), ("PGI402", "progress", "OUT 1040Z"), ("PGI402", "telex", "")])
        result = self.read(station="PACOPS", callsign="pgi402", status="review", pilot_id="PAC0001", kind="telex", booking_at="50")
        self.assertEqual(result["rows"][0]["body"], "FIRST")
        self.assertEqual(result["rows"][0]["booking_at"], 50)
        self.assertTrue(self.read(callsign="PGI402", size=1)["has_more"])
        self.assertEqual(self.read(callsign="PGI999")["rows"], [])
        self.assertEqual(self.read(direction="out")["rows"], [])
        self.assertEqual(self.read(status="ignored")["rows"][0]["body"], None)
        self.assertEqual(self.read(status="review", station="PACLD")["rows"][0]["body"], "")
        self.update("INSERT INTO hoppie_oooi VALUES ('PAC0001',50,'off','legacy','sent',NULL,100)")
        ops = self.read(source="ops")["rows"][0]
        self.assertIsNone(ops["body"])
        self.assertIsNone(ops["callsign"])
        book = {"uplinks": [0, "bad value", {"id": "active", "at": 101, "from": "PACLD", "kind": "loadsheet",
                                                          "text": "DOC", "hoppie": None}]}
        self.update("INSERT INTO bookings VALUES (?,?,?)", ("PAC0001", json.dumps(book), 50))
        self.assertEqual(self.read(source="printer")["rows"][0]["status"], "printer")
        self.update("DELETE FROM bookings")
        self.assertEqual(self.read(source="printer")["rows"], [])
        self.assertEqual(len(self.read(source="ops")["rows"]), 1)
        self.poll.assert_not_called()

    def test_manual_sent_rejected_unconfirmed_and_idempotent(self):
        for outcome, label in ((None, "sent"), ("Hoppie refused the request.", "failed"),
                               (hoppie.UNCONFIRMED + " (timeout).", "unconfirmed")):
            self.send.return_value = outcome
            packet = self.packet()
            response = self.post("send", packet)
            self.assertEqual(response.status_code, 200, response.json)
            self.assertEqual(response.json["status"], label)
            self.assertNotIn("FIXTURECODE", response.get_data(as_text=True))
            repeat = self.post("send", packet)
            self.assertTrue(repeat.json["duplicate"])
            self.assertEqual(repeat.json["id"], response.json["id"])
            self.assertEqual(self.post("send", packet | {"message": "DIFFERENT"}).status_code, 409)
            self.update("UPDATE hoppie_outbound SET created_at=created_at-10 WHERE id=?", (response.json["id"],))
        result = self.read(source="outbox", callsign="PGI402", station="PACLD")
        self.assertEqual(len(result["rows"]), 3)
        self.assertTrue(all(r["actor"] == "PAC0001" and r["attempt_at"] for r in result["rows"]))
        self.assertEqual(self.send.call_count, 3)

    def test_invalid_disabled_stage_credential_and_pacing(self):
        for changes in ({"station": "PACMX"}, {"recipient": "PGI-4"}, {"message": "{}"}, {"message": "🚀"},
                        {"message": "NO FIXTURECODE"}, {"confirmed": False}, {"message": "A" * 1001}):
            self.assertEqual(self.post("send", self.packet(**changes)).status_code, 400, changes)
        self.assertEqual(self.post("send", self.packet(station="PACOPS")).status_code, 409)
        self.staging.return_value = True
        self.assertEqual(self.post("stations/PACOPS", {"enabled": True}).status_code, 409)
        self.assertEqual(self.post("send", self.packet()).status_code, 409)
        self.send.assert_not_called()
        self.staging.return_value = False
        self.assertEqual(self.post("send", self.packet()).status_code, 200)
        self.assertEqual(self.post("send", self.packet()).status_code, 429)
        self.update("UPDATE hoppie_outbound SET created_at=created_at-10")
        with patch.object(staff_hoppie, "MANUAL_DAY_LIMIT", 1):
            self.assertEqual(self.post("send", self.packet()).status_code, 429)
        self.assertEqual(self.send.call_count, 1)

    def test_concurrent_submission_and_interrupted_record_is_never_relayed_twice(self):
        packet = self.packet()
        entered, done = Event(), Event()

        def relay(*args, **kwargs):
            entered.set()
            self.assertTrue(done.wait(10))
            return None

        self.send.side_effect = relay
        other, token = self.login()
        with ThreadPoolExecutor(1) as pool:
            future = pool.submit(self.post, "send", packet)
            try:
                self.assertTrue(entered.wait(10))
                duplicate = self.post("send", packet, client=other, csrf=token)
                self.assertTrue(duplicate.json["duplicate"])
                self.assertEqual(duplicate.json["status"], "unconfirmed")
            finally:
                done.set()
            self.assertEqual(future.result().json["status"], "sent")
        self.send.assert_called_once()
        interrupted = self.packet()
        with closing(self.A.db()) as con, con:
            staff_hoppie.start_outbound(con, uuid4().hex, "PACLD", "PGI402", "telex", interrupted["message"], "FIXTURECODE",
                                        request_key=f"manual:PAC0001:{interrupted['request_id']}", actor="PAC0001")
        self.assertEqual(self.post("send", interrupted, client=other, csrf=token).json["status"], "unconfirmed")
        self.send.assert_called_once()

    def test_reply_review_and_history_after_booking_removal(self):
        self.assertEqual(self.post("stations/PACOPS", {"enabled": True}).status_code, 200)
        self.batch([("PGI402", "telex", "AT THE GATE"), ("PGI403", "telex", "SECRET FIXTURECODE")], station="PACOPS",
                   bindings={"PGI402": [("PAC0001", 80, True)]})
        source = self.read(station="PACOPS", status="review")["rows"][0]
        ref = int(source["ref"])
        self.assertEqual(self.post("send", self.packet(reply_to=ref)).status_code, 409)
        result = self.post("send", self.packet(station="PACOPS", reply_to=ref, message="COPY"))
        self.assertEqual(result.status_code, 200, result.json)
        self.assertEqual(self.send.call_args.kwargs["station"], "PACOPS")
        self.update("INSERT INTO bookings VALUES ('PAC0001','{}',80)")
        self.update("DELETE FROM bookings")
        saved = self.read(source="outbox")["rows"][0]
        self.assertEqual((saved["reply_to"], saved["pilot_id"], saved["booking_at"]), (ref, "PAC0001", 80))
        self.assertEqual(self.post("review", {"source": "inbox", "ref": str(ref), "note": "Closed FIXTURECODE"}).status_code, 200)
        self.assertEqual(self.read(station="PACOPS", attention="1")["rows"], [])
        row = self.read(callsign="PGI402", station="PACOPS")["rows"][0]
        self.assertEqual(row["status"], "review")
        self.assertEqual((row["reviewed_by"], row["resolution"]), ("PAC0001", "Closed [redacted]"))
        self.assertNotIn("FIXTURECODE", str(self.rows("SELECT body,detail FROM hoppie_inbox")))
        self.send.assert_called_once()

    def test_station_isolation_health_and_partial_poll(self):
        A = self.A
        A._hoppie_poll_cycle("FIXTURECODE", "PACOPS")
        self.poll.assert_not_called()
        self.assertEqual(self.post("stations/PACOPS", {"enabled": True}).status_code, 200)
        self.poll.side_effect = hoppie.PollError("Malformed Hoppie poll response", [("PGI402", "telex", "OPS RECEIVED")])
        with hoppie.station_lock(self.data) as owner:
            self.assertTrue(owner)
            A._hoppie_poll_cycle("FIXTURECODE")
            self.poll.assert_not_called()
            A._hoppie_poll_cycle("FIXTURECODE", "PACOPS")
        self.poll.assert_called_once_with("FIXTURECODE", station="PACOPS")
        self.assertEqual(len(self.read(station="PACOPS")["rows"]), 2)

        status = {s["station"]: s for s in self.client.get("/api/staff/hoppie/stations").json["stations"]}
        self.assertIsNotNone(status["PACOPS"]["last_attempt"])
        self.assertIsNone(status["PACLD"]["last_attempt"])
        self.assertIn("Malformed", status["PACOPS"]["last_error"])
        self.assertFalse(status["PACOPS"]["last_success"])
        self.assertEqual(self.post("stations/PACOPS", {"enabled": False}).status_code, 200)
        self.assertEqual(len(self.read(station="PACOPS")["rows"]), 2)

    def test_reliability_poller_can_write_its_original_gate_after_migration(self):
        self.update("INSERT OR REPLACE INTO hoppie_station VALUES ('PACLD', 1234)")
        status = {row["station"]: row for row in self.client.get("/api/staff/hoppie/stations").json["stations"]}
        self.assertEqual(status["PACLD"]["next_poll_at"], 1234)
        self.assertTrue(status["PACLD"]["enabled"])
        self.assertFalse(status["PACOPS"]["enabled"])

    def test_review_releases_backpressure_without_relay_and_retains_until_age_limit(self):
        A = self.A
        self.batch([("PGI402", "telex", "GATE READY")])
        with patch.object(A, "HOPPIE_REVIEW_LIMIT", 1):
            A._hoppie_poll_cycle("FIXTURECODE")
            self.poll.assert_not_called()
            ref = self.read()["rows"][0]["ref"]
            self.assertEqual(self.post("review", {"source": "inbox", "ref": ref}).status_code, 200)
            A._hoppie_poll_cycle("FIXTURECODE")
            self.poll.assert_called_once()
        self.assertEqual(self.read()["rows"][0]["status"], "review")
        with closing(A.db()) as con, con:
            staff_hoppie.prune(con, time.time() + 31 * 86400)
        self.assertEqual(self.read()["rows"], [])
        self.send.assert_not_called()


if __name__ == "__main__":
    unittest.main()
