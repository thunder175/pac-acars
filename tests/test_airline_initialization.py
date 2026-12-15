"""Offline, fresh-interpreter checks for both startup paths, dispatch and recovery."""
from contextlib import closing
import json
import os
from pathlib import Path
import secrets
import shutil
import sqlite3
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
FIXTURES = ROOT / "tests/fixtures"
PROFILE = json.loads((FIXTURES / "independent_airline.json").read_text())
FOUNDER = "EX0041"


def launch(folder, scenario):
    env = dict(os.environ, PAC_DATA_DIR=str(folder), PAC_STAGING="1", PAC_INIT_TEST="1")
    subprocess.run([sys.executable, __file__, scenario], env=env, cwd=ROOT, check=True)


def records(folder):
    with closing(sqlite3.connect(folder / "logbook.db")) as con:
        return {t: con.execute(f"SELECT * FROM {t} ORDER BY rowid").fetchall()
                for t in ("pilots", "pireps", "bookings", "wallet", "airframes", "company_ledger",
                          "cargo_shipments", "jobs", "live_missions", "events", "news", "urgent")}


def invalid_inputs(root):
    import airline_init
    import economics
    import va
    zero = {"starting_capital": 0}
    assert economics.starting_capital(zero, independent=False) == economics.DEFAULT_START_CAPITAL
    assert economics.starting_capital(zero, independent=True) == 0
    path = root / "logbook.db"
    source = root / "airline_init.json"
    for changes in ({"version": True}, {"icao": "xx"}, {"pilot_prefix": "../"}, {"founder_number": 0},
                    {"founder_rank": "Administrator"}, {"hubs": ["XXXX"]}, {"starting_capital": -1},
                    {"password_hash": "unsupported"}, {"airframes": PROFILE["airframes"] * 2},
                    {"routes": PROFILE["routes"] * 2}, {"airframes": [dict(PROFILE["airframes"][0], simbrief_airframe="unknown")]}):
        source.write_text(json.dumps(dict(PROFILE, **changes)))
        try:
            airline_init.resolve(path, PROFILE["hubs"], ["B738F"], va.RANKS)
        except ValueError:
            continue
        raise AssertionError(changes)
    assert not path.exists()
    with closing(sqlite3.connect(":memory:")) as con:
        con.execute("BEGIN IMMEDIATE")
        airline_init.install(con, PROFILE)
        con.rollback()
        assert not con.execute("SELECT 1 FROM sqlite_master WHERE name='airline_initialization'").fetchone()
        airline_init.install(con, PROFILE)
        for other in (None, dict(PROFILE, founder_number=7)):
            try:
                airline_init.install(con, other)
            except ValueError:
                continue
            raise AssertionError("Accepted a different installation")


def scenarios(root):
    invalid_inputs(root)
    for case in ("legacy", "independent", "empty"):
        data = root / case
        data.mkdir()
        source = data / "airline_init.json"
        if case != "legacy":
            profile = PROFILE if case == "independent" else dict(PROFILE, starting_capital=0, airframes=[], routes=[])
            source.write_text(json.dumps(profile))
        launch(data, case)
        before = records(data)
        source.write_text(json.dumps(dict(PROFILE, founder_number=88, starting_capital=9000)))
        shutil.copytree(FIXTURES / "themes/meridian-test", data / "themes/meridian-test")
        (data / "display_identity.json").write_text(json.dumps({"theme": "meridian-test"}))
        launch(data, "restart-" + case)
        assert records(data) == before
        print("ok", case, "restart with different profile and theme")
    recovered = root / "recovery"
    recovered.mkdir()
    shutil.unpack_archive(root / "backup.zip", recovered)
    launch(recovered, "recovered")
    assert records(recovered) == records(root / "independent")


def post(client, url, **body):
    result = client.post("/api/" + url, json=body)
    assert result.status_code == 200, (url, result.status_code, result.json.get("error"))
    return result.json


def fly_route(app, pilot, password):
    from flightgen import fly
    from tracker import FlightRecorder
    import analysis
    booking = post(pilot, "booking", mission_id="XFT2401", aircraft="B738F", airframe="NT01EX")
    assert booking["flight_number"] == "XFT2401" and app.atc_callsign(booking) == "XFT2401"
    release = pilot.get("/api/dispatch").json
    assert release["paper"]["callsign"] == "EXAMPLE 2401"
    post(pilot, "dispatch/sign", requested_at=release["requested_at"], revision=release["revision"], reviewed=True, notoc=True)
    acars = app.app.test_client()
    token = post(acars, "auth/token", pilot_id="EX0042", password=password)["token"]
    acars.environ_base["HTTP_AUTHORIZATION"] = "Bearer " + token
    hello = acars.get("/api/acars/app/hello").json
    assert hello["pilot"]["id"] == "EX0042" and hello["airline"] == PROFILE["name"]
    context = dict(source="MSFS", requested_at=booking["requested_at"])
    post(acars, "acars/app/start", **context)
    recorder = FlightRecorder(booking)
    rw = analysis.runways(app.RESOURCE_DATA)
    for sample in fly("KSEA", rw["KSEA"][0][0], "KSFO", rw["KSFO"][0][0], td_fpm=-150):
        recorder.update(sample)
    assert post(acars, "acars/app/complete", record=recorder.export(), **context)["draft"]
    post(pilot, "pirep", remarks="Synthetic route")
    with app.db() as con:
        rows = con.execute("SELECT pilot_id,flight_number,airframe,profit FROM pireps").fetchall()
        assert len(rows) == 1 and tuple(rows[0][:3]) == ("EX0042", "XFT2401", "NT01EX") and rows[0][3] is not None


def exercise(case):
    import app
    import va
    import auth
    import company
    import group
    staff = app.app.test_client()
    if case.startswith("restart-"):
        assert b"Meridian Test Cargo" in staff.get("/").data
    if case.endswith("legacy"):
        assert auth.founder_id() == "PAC0001" and app.AIRLINE is None and "PAC1022" in app.ROUTES
        if case == "legacy":
            assert va.airframes() and app.MISSIONS and app.PARTNERS
            with app.db() as con:
                con.execute("DELETE FROM airframes")
                con.execute("INSERT INTO bookings (pilot_id,data,requested_at) VALUES ('PAC0001','{}',123)")
                con.execute("INSERT INTO pireps (pilot_id,flight_number,profit) VALUES ('PAC0001','PAC0007',44)")
                con.execute("INSERT INTO wallet (pilot_id,amount) VALUES ('PAC0001',123)")
                con.execute("INSERT INTO company_ledger (amount,ref) VALUES (-22,'history')")
        else:
            assert not va.airframes()
        return
    assert auth.founder_id() == FOUNDER and app.founder_pid() == FOUNDER
    assert not app.MISSIONS and not app.PARTNERS and not va.TOURS and not va.ROTATIONS and not group.GATEWAYS
    assert not va.site()["discord_widget"] and not va.site()["contact_email"]
    assert not app.hoppie.logon(app.DATA)
    assert app.SI._airline_block(app.settings()).startswith("Virtual cargo airline: Example Freight.")
    assert not app.settings()["cargo_orders_enabled"] and va.LIVE_HUBS == PROFILE["hubs"]
    assert not va.refresh_jobs_today() and not va.refresh_mission_board() and not va.refresh_urgent_missions()
    if case.endswith("empty"):
        assert not app.FLEET and not va.airframes() and not app.ROUTES and app.settings()["starting_capital"] == 0
    else:
        assert list(app.FLEET) == ["B738F"] and list(app.ROUTES) == ["XFT2401"]
        assert app.settings()["starting_capital"] == PROFILE["starting_capital"]
        assert app.FLEET["B738F"]["registrations"] == ["NT01EX"]
        assert not any(app.FLEET["B738F"].get(k) for k in ("simbrief_airframe", "simbrief_airframe_xp"))
    if case.startswith("restart-") or case == "recovered":
        assert not auth.setup_needed()
        return
    with app.db() as con:
        assert [tuple(row) for row in con.execute("SELECT id, name, hub, location, rank_override, password_hash FROM pilots")] == [
            (FOUNDER, "Sample Founder", "KSEA", "KSEA", "Captain", None)]
        assert not con.execute("SELECT 1 FROM pireps").fetchone()
        company.migrate(con)
        assert company.roles_of(con, FOUNDER) == {"ceo"}
    assert auth.setup_needed() and staff.get("/api/staff/overview").status_code == 401
    assert post(staff, "auth/setup", password=secrets.token_hex(16))["pilot"]["id"] == FOUNDER
    assert staff.post("/api/auth/setup", json={}).status_code == 409
    assert staff.post("/api/settings", json={"pilot_id": "PAC0001"}).status_code == 400
    assert "partial" not in staff.get("/api/bootstrap").json
    if case == "empty":
        assert staff.get("/api/finance").json["cash"] == 0
        return
    assert va.simbrief_sheet("B738F")["callsign"] == "EXAMPLE"
    assert app.site_flight_number({"airline": "XFT", "flight_number": "23"}, "") == "XFT23"
    assert app.build_charter(dict(aircraft="B738F", origin="KSEA", destination="KSFO",
                                  payload_lbs=2000, flight_number="8123"))[0]["id"] == "XFT8123"
    pilot = app.app.test_client()
    post(pilot, "applications", name="Sample Pilot", email="sample@example.invalid", country="US", simulator="MSFS",
         hub="KSEA", experience="100 hours", motivation="Practice a freight flight", handbook=True, agree=True, read_handbook=True)
    ident = staff.get("/api/staff/overview").json["applications"][0]["id"]
    pid = post(staff, f"staff/applications/{ident}", action="approve")["pilot_id"]
    assert pid == "EX0042"
    link = post(staff, f"staff/pilots/{pid}/signin-link")["link"]
    password = secrets.token_hex(16)
    post(pilot, "auth/accept", token=link.split("set-password=")[1], password=password)
    assert pilot.get("/api/staff/overview").status_code == 403
    fly_route(app, pilot, password)
    app.full_backup_zip(app.DATA.parent / "backup.zip")


if __name__ == "__main__":
    if len(sys.argv) == 1:
        with tempfile.TemporaryDirectory() as temp:
            scenarios(Path(temp))
    else:
        assert os.environ.get("PAC_INIT_TEST") == "1"
        exercise(sys.argv[1])
