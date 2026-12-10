"""Offline read-only staff Hoppie journal tests; no network or production DB."""
import ast
import json
import pathlib
import sqlite3
import sys
import unittest
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from staff_hoppie import audit_page


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.con = sqlite3.connect(":memory:")
        self.addCleanup(self.con.close)
        self.con.row_factory = sqlite3.Row
        self.con.executescript("""
        CREATE TABLE hoppie_inbox (id INTEGER PRIMARY KEY, received_at REAL, sender TEXT, kind TEXT, body TEXT, status TEXT, detail TEXT, updated_at REAL, pilot_id TEXT, booking_at REAL);
        CREATE TABLE hoppie_oooi (pilot_id TEXT, booking_at REAL, event TEXT, uplink_id TEXT, status TEXT, detail TEXT, updated_at REAL);
        CREATE TABLE bookings (pilot_id TEXT, requested_at REAL, data TEXT);
        INSERT INTO hoppie_inbox VALUES
          (1,100,'PGI123','telex','REQ LS','done',NULL,101,'P1',50),
          (2,200,'PGI456','telex','','ignored','Unsupported',201,NULL,NULL),
          (3,300,'PGI123','telex','REQ LS','review','Uncertain',301,'P1',50);
        INSERT INTO hoppie_oooi VALUES ('P2',90,'off','ops-1','sent',NULL,500);
        """)
        self.con.execute("INSERT INTO bookings VALUES (?,?,?)", ("P1", 50, json.dumps({"uplinks": [
            {"id": "printer-1", "at": 400, "from": "PACLD", "kind": "loadsheet", "text": "<script>not executable</script>", "hoppie": "sent"},
            {"id": "printer-2", "at": 401, "from": "PACOPS", "kind": "oooi", "text": "ACK", "hoppie": "Hoppie delivery unconfirmed"},
            {"id": "printer-3", "at": 402, "from": "OTHER", "text": "unrelated"}]})))
        self.con.commit()

    def test_filter_and_page(self):
        first = audit_page(self.con, callsign="PGI123", size=1)
        self.assertTrue(first["has_more"])
        self.assertEqual(first["rows"][0]["ref"], "3")
        second = audit_page(self.con, callsign="PGI123", size=1, page=2)
        self.assertFalse(second["has_more"])
        self.assertEqual(second["rows"][0]["ref"], "1")
        self.assertEqual(audit_page(self.con, status="ignored")["rows"][0]["body"], "")

    def test_ops_survives_filing(self):
        row = audit_page(self.con, "ops")["rows"][0]
        self.assertEqual(row["status"], "sent")
        self.assertEqual(row["station"], "PACOPS")
        self.assertIsNone(row["body"])
        self.assertIsNone(row["callsign"])

    def test_printer_is_active_only(self):
        result = audit_page(self.con, "printer")
        self.assertEqual([r["ref"] for r in result["rows"]], ["printer-2", "printer-1"])
        self.assertEqual(result["rows"][0]["status"], "unconfirmed")
        self.assertEqual(result["rows"][1]["body"], "<script>not executable</script>")
        self.con.execute("DELETE FROM bookings")
        self.assertEqual(audit_page(self.con, "printer")["rows"], [])
        self.assertEqual(len(audit_page(self.con, "ops")["rows"]), 1)

    def test_bad_params_and_no_mutation(self):
        before = self.con.total_changes
        for kwargs in ({"source": "unknown"}, {"status": "' OR 1=1"}, {"callsign": "%"}, {"page": 0},
                       {"size": 101}, {"source": "ops", "callsign": "PGI123"}):
            with self.assertRaises(ValueError):
                audit_page(self.con, **kwargs)
        audit_page(self.con)
        self.assertEqual(before, self.con.total_changes)

    def test_explicit_staff_gate(self):
        # Exercise the actual endpoint in isolation without starting PAC workers.
        from flask import Flask, jsonify, request
        from contextlib import closing
        from types import SimpleNamespace
        app = Flask(__name__)
        tree = ast.parse((ROOT / "app.py").read_text(encoding="utf-8"))
        tree.body = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "staff_hoppie_audit"]
        ns = {"app": app, "jsonify": jsonify, "request": request, "closing": closing,
              "db": lambda: self.fail("Unauthorized request reached database")}
        fake_auth = SimpleNamespace(is_staff=lambda: False)
        with patch.dict(sys.modules, {"auth": fake_auth}):
            exec(compile(tree, "app.py", "exec"), ns)
            self.assertEqual(app.test_client().get("/api/staff/hoppie/audit").status_code, 403)


if __name__ == "__main__":
    unittest.main()
