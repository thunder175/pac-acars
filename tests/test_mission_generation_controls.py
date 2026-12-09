"""Verify saved board and cargo stock settings against isolated operations data."""
import json
import os
from pathlib import Path
import random
import shutil
import sqlite3
import sys
import tempfile
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
STAFF_ROUTE = "/api/staff/mission-generation"


def exercise(A):
    import auth
    import cargo_orders
    import mission_worker
    import missiongen
    import va

    staff = A.app.test_client()
    pilot = A.app.test_client()
    password = "B1-Staff-Test-Password"
    assert staff.post("/api/auth/setup", json={"password": password}).status_code == 200
    with A.db() as con:
        con.execute("INSERT INTO pilots (id,name,status,staff,password_hash) VALUES (?,?,?,?,?)",
                    ("PAC0002", "Pilot", "Active", 0, auth.generate_password_hash(password)))
    assert pilot.post("/api/auth/login", json={"pilot_id": "PAC0002", "password": password}).status_code == 200
    assert pilot.get(STAFF_ROUTE).status_code == 403
    assert A.app.test_client().get(STAFF_ROUTE).status_code == 401
    assert pilot.post("/api/settings", json={"mission_generation": {}, "cargo_orders_interval_minutes": 60}).status_code == 403

    def save(values, status=200):
        response = staff.post("/api/settings", json=values)
        assert response.status_code == status, response.get_json()

    defaults = staff.get(STAFF_ROUTE).json["policy"]
    assert {key: v for key, v in defaults.items() if key != "category_weights"} == {
        "board_size": 14, "local_target": 3, "min_days": 1.5, "max_days": 6, "repeat_days": 10, "classic_percent": 20,
    }
    assert defaults["category_weights"] == {s["category"]: 1 for s in missiongen.SCENARIOS}
    assert cargo_orders.policy(A.settings())["interval_minutes"] == 30
    for invalid in (
        {"board_size": True}, {"board_size": 1, "local_target": 2}, {"board_size": 29},
        {"min_days": 7, "max_days": 6}, {"max_days": "6"}, {"repeat_days": 31}, {"classic_percent": -1},
        {"category_weights": {"Express": -0.01}}, {"category_weights": {"Unknown": 0}},
        {"category_weights": {"Express": None}}, None,
    ):
        save({"mission_generation": invalid}, 400)
    for invalid in (9, 1441, False, 60.5):
        save({"cargo_orders_interval_minutes": invalid}, 400)
    assert staff.get(STAFF_ROUTE).json["policy"] == defaults

    now = time.time()
    here = va.HOME_BASE
    scenarios = [
        {"category": "Express", "key": "express", "weight": 3, "months": None, "from": missiongen.ANY},
        {"category": "Premium", "key": "motorsport", "weight": 4, "months": None, "from": missiongen.ANY},
        {"category": "Medical", "key": "medical", "weight": 5, "months": None, "from": missiongen.ANY},
    ]
    draws = []
    base_random = random.Random

    class ObservedRandom(base_random):
        def choices(self, population, weights=None, **kwargs):
            draws.append(list(weights))
            return super().choices(population, weights, **kwargs)

    attempts = []

    def scenario(rng, sc, con, focus, recent, origin=None, dest=None, **kwargs):
        attempts.append((sc["key"], origin, recent.copy()))
        return {"scenario": sc["key"], "origin": {"icao": origin or "KLAX"},
                "destination": {"icao": dest or f"TEST{len(attempts)}"}}

    def board_rows():
        with A.db() as con:
            return mission_worker.rows(con, "live_missions")

    with patch.object(missiongen, "SCENARIOS", scenarios), patch.object(va, "_scenario_mission", scenario), \
            patch.object(va, "_race_flyaway_leg", return_value=None), patch.object(va.time, "time", return_value=now):
        # Missing settings and explicit defaults take the same random path and publish identical offers.
        missing = va.refresh_mission_board(here=here)
        with A.db() as con:
            con.execute("DELETE FROM live_missions")
        save({"mission_generation": defaults | {"category_weights": {}}})
        attempts.clear()
        assert va.refresh_mission_board(here=here) == missing
        with A.db() as con:
            con.execute("DELETE FROM live_missions")
            con.execute("INSERT INTO live_missions VALUES (?,?,?,?,?,?,?)",
                        ("prior", "{}", "prior|KLAX|KJFK", now - 86400, now - 1, "expired", None))
            con.execute("INSERT INTO live_missions VALUES (?,?,?,?,?,?,?)",
                        ("older", "{}", "older|KLAX|KJFK", now - 3 * 86400, now - 1, "expired", None))
        values = {"board_size": 5, "local_target": 2, "min_days": 2, "max_days": 2,
                  "repeat_days": 2, "classic_percent": 0,
                  "category_weights": {"Express": 2, "Premium": 0, "Medical": 0.5}}
        save({"mission_generation": values, "cargo_orders_interval_minutes": 60})
        assert json.loads(A.SETTINGS_PATH.read_text())["mission_generation"] == values
        assert staff.get(STAFF_ROUTE).json["policy"] == values
        attempts.clear()
        with patch.object(random, "Random", ObservedRandom), patch.object(va, "_race_flyaway_leg", return_value=("KLAX", "KJFK")), \
                patch.object(va, "refresh_jobs_today", lambda **kw: None), \
                patch.object(va, "refresh_urgent_missions", lambda **kw: None):
            assert mission_worker._run_once()
        assert draws == [[2, 0.5]] * 2 + [[6, 2.5]] * 3
        assert {key for key, _, _ in attempts} <= {"express", "medical"}
        assert all("prior|KLAX|KJFK" in recent for _, _, recent in attempts)
        assert all("older|KLAX|KJFK" not in recent for _, _, recent in attempts)
        assert attempts[0][1] == here and attempts[1][1] == here
        published = board_rows()
        open_ids = [key for key, row in published.items() if row[5] == "open"]
        assert len(open_ids) == 5
        assert all(published[key][4] == now + 2 * 86400 for key in open_ids)
        booked = open_ids[0]
        with A.db() as con:
            con.execute("UPDATE live_missions SET status='booked',pilot_id=? WHERE id=?", ("PAC0002", booked))
            con.execute("INSERT INTO bookings VALUES (?,?,?)", ("PAC0002", json.dumps({"mission": {"id": booked}}), now))
            original_booking = mission_worker.rows(con, "bookings")
        before = board_rows()
        # A full board defers a calendar flyaway without withdrawing any existing offers.
        save({"mission_generation": {"board_size": 1, "local_target": 0}})
        with patch.object(va, "_race_flyaway_leg", return_value=("KLAX", "KJFK")):
            va.refresh_mission_board(here=here)
        assert board_rows() == before
        with A.db() as con:
            assert mission_worker.rows(con, "bookings") == original_booking

        save({"mission_generation": {**values, "board_size": 6, "repeat_days": 0,
                                     "category_weights": {s["category"]: 0 for s in scenarios}}})
        attempts.clear()
        va.refresh_mission_board(here=here)
        assert not attempts and board_rows() == before
        save({"mission_generation": {**values, "repeat_days": 0, "classic_percent": 100,
                                     "local_target": 0, "category_weights": {s["category"]: 0 for s in scenarios}}})
        va.refresh_mission_board(here=here)
        added = [row for key, row in board_rows().items() if key not in before]
        assert len(added) == 1 and json.loads(added[0][1])["classic"]

    with sqlite3.connect(":memory:") as con, patch.object(cargo_orders, "withdraw_stale", return_value=0), \
            patch.object(cargo_orders, "stock_seasons", return_value=0), patch.object(cargo_orders, "learn"), \
            patch.object(cargo_orders.accounts, "refresh"), patch.object(cargo_orders.lane_rep, "compute"):
        def restock(seconds, settings, force=False):
            cargo_orders.tick(con, [], {}, {}, settings, now=10_000 + seconds, force=force)
            return con.execute("SELECT last FROM cargo_orders_state").fetchone()[0]

        assert restock(0, {}) == 10_000
        assert restock(1799, {}) == 10_000
        assert restock(1800, {}) == 11_800
        assert restock(5399, A.settings()) == 11_800
        assert restock(5400, A.settings()) == 15_400
        assert restock(5401, A.settings(), force=True) == 15_401
    archive = A.full_backup_zip(A.DATA / "settings-test.zip")
    saved_policy = staff.get(STAFF_ROUTE).json["policy"]
    save({"mission_generation": {}, "cargo_orders_interval_minutes": 30})
    assert staff.get(STAFF_ROUTE).json["policy"] == defaults
    with archive.open("rb") as backup:
        assert staff.post("/api/staff/backup/restore", data={"backup": (backup, "settings-test.zip")}).status_code == 200
    assert staff.get(STAFF_ROUTE).json["policy"] == saved_policy
    assert staff.get("/api/staff/cargo-stock").json["policy"]["interval_minutes"] == 60


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    with tempfile.TemporaryDirectory(prefix="pac-mission-generation-") as data:
        os.environ.update(PAC_DATA_DIR=data, PAC_STAGING="1")
        shutil.copy2(ROOT / "data" / "runways.json", data)
        import app

        exercise(app)
        print("Mission generation settings, worker, bookings and cargo stock timing passed.")
