"""Independent staff forms publish only the fields they own."""

import os
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Barrier

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def run():
    import app as A
    import fuel_pricing as fuel
    import va

    owner = A.app.test_client()
    assert (
        owner.post(
            "/api/auth/setup", json={"password": "Local-Staff-Fixture-123"}
        ).status_code
        == 200
    )
    A.patch_settings({"acmi_min_rate_cents": 955000})
    stops = dict(
        A.settings()["technical_stop_policy"],
        airports=[{"icao": "KABQ", "classification": "preferred"}],
    )
    policy = dict(fuel.defaults(), mode=fuel.MANUAL_REGIONAL)
    jobs = [
        ("staff/site", {"tagline": "Home"}),
        ("staff/site", {"letters_from": "Test desk"}),
        ("staff/site", {"interline_badge": False}),
        ("settings", {"enforce_ranks": False}),
        ("settings", {"starting_capital": 23400000}),
        ("settings", {"technical_stop_policy": stops}),
        ("settings", {"filing_icao": "TST"}),
        ("staff/fuel", {"policy": policy, "manual": 3.21}),
        ("staff/mail", {"mail_from_name": "Test airline"}),
        ("staff/discord", {"arrivals": False}),
        ("staff/bridge", {"url": "https://example.invalid"}),
        ("staff/group", {"hub_url": "https://group.invalid"}),
        ("staff/conflict-zones", {"enabled": False}),
    ]
    barrier = Barrier(len(jobs), timeout=30)

    def publish(job):
        path, body = job
        client = A.app.test_client()
        with client.session_transaction() as session:
            session["pid"] = "PAC0001"
        headers = {}
        if path == "staff/fuel":
            headers["X-Fuel-CSRF"] = client.get("/api/staff/fuel").json["csrf"]
        barrier.wait()
        response = client.post("/api/" + path, json=body, headers=headers)
        assert response.status_code == 200, path

    with ThreadPoolExecutor(len(jobs)) as pool:
        list(pool.map(publish, jobs))
    s = A.load_json(A.SETTINGS_PATH, {})
    for k, v in {
        "enforce_ranks": False,
        "starting_capital": 23400000,
        "filing_icao": "TST",
        "fuel_price_gal": 3.21,
        "acmi_min_rate_cents": 955000,
        "mail_from_name": "Test airline",
        "discord_arrivals": False,
        "bridge_url": "https://example.invalid",
        "group_hub_url": "https://group.invalid",
        "conflict_zones_enabled": False,
    }.items():
        assert s[k] == v, k
    assert s["technical_stop_policy"]["airports"] == {"KABQ": "preferred"}
    assert s["fuel_economy"]["mode"] == "manual_regional"
    site = va.site()
    assert (
        site["tagline"] == "Home"
        and site["letters_from"] == "Test desk"
        and site["interline_badge"] is False
    )
    for path, field in [("group", "key"), ("pra-pass", "secret")]:
        url = "/api/staff/" + path
        issued = owner.post(url, json={"new_" + field: True}).json[field]
        assert issued and not owner.get(url).json[field]
        assert issued not in owner.get("/api/bootstrap").text
    with closing(A.db()) as con, con:
        con.execute(
            "INSERT INTO pilots(id,name,status,password_hash) VALUES ('PAC0092','Restricted','Active','fixture')"
        )
        con.execute("INSERT INTO roles(pilot_id,role) VALUES ('PAC0092','dispatcher')")
    restricted = A.app.test_client()
    with restricted.session_transaction() as session:
        session["pid"] = "PAC0092"
    for path, body in jobs:
        assert restricted.post("/api/" + path, json=body).status_code == 403, path
    print(
        "ok  13 independent concurrent saves, ACMI retained, credentials redacted, dispatcher denied"
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as data:
        os.environ.update(PAC_DATA_DIR=data, PAC_STAGING="1", EIA_API_KEY="")
        shutil.copy(ROOT / "data/runways.json", data)
        run()
