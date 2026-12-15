"""One-time, deployment-owned operational identity. Never read presentation settings here."""
from contextlib import closing
import json
import re
import sqlite3


def _require(ok, field):
    if not ok:
        raise ValueError(f"Invalid airline initialization field: {field}")


def _unique(pairs):
    result = dict(pairs)
    _require(len(pairs) == len(result), "duplicate key")
    return result


def validate(p, airports, aircraft, ranks):
    required = {"version", "name", "pilot_prefix", "founder_name", "founder_number",
                "founder_rank", "icao", "callsign", "hubs", "starting_capital"}
    _require(isinstance(p, dict) and required <= p.keys() <= required | {"airframes", "routes"}, "keys")
    _require(type(p["version"]) is int and p["version"] == 1, "version")
    for key, pattern in (("pilot_prefix", "[A-Z]{2,5}"), ("icao", "[A-Z]{3}"),
                         ("callsign", "[A-Z][A-Z0-9 ]{0,23}"),
                         ("name", r"[\w][\w .&'()-]{0,79}"), ("founder_name", r"[\w][\w .'-]{0,79}")):
        value = p[key]
        _require(isinstance(value, str) and value == value.strip() and re.fullmatch(pattern, value), key)
    _require(type(p["founder_number"]) is int and 1 <= p["founder_number"] <= 9999, "founder_number")
    _require(p["founder_rank"] in [r["name"] for r in ranks], "founder_rank")
    cash = p["starting_capital"]
    _require(type(cash) is int and 0 <= cash <= 10**12, "starting_capital")
    hubs = p["hubs"]
    _require(isinstance(hubs, list) and 1 <= len(hubs) <= 12 and
             all(isinstance(h, str) and h in airports for h in hubs) and len(set(hubs)) == len(hubs), "hubs")
    regs = set()
    _require(isinstance(p.get("airframes", []), list), "airframes")
    for frame in p.get("airframes", []):
        _require(isinstance(frame, dict) and frame.keys() == {"reg", "type", "base"}, "airframes")
        reg = frame["reg"]
        _require(isinstance(reg, str) and re.fullmatch("[A-Z0-9][A-Z0-9-]{1,11}", reg)
                 and reg not in regs, "reg")
        _require(isinstance(frame["type"], str) and frame["type"] in aircraft, "type")
        _require(frame["base"] in hubs, "base")
        regs.add(reg)
    numbers = set()
    _require(isinstance(p.get("routes", []), list), "routes")
    for route in p.get("routes", []):
        _require(isinstance(route, dict) and route.keys() == {"number", "origin", "destination"}, "routes")
        number = route["number"]
        _require(type(number) is int and 1000 <= number < 6000 and number not in numbers, "number")
        _require(all(isinstance(route[k], str) and route[k] in airports for k in ("origin", "destination")), "airport")
        numbers.add(number)
    return p


def _stored(con):
    tables = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
    if "airline_initialization" not in tables:
        return bool(tables), None
    row = con.execute("SELECT profile FROM airline_initialization WHERE id=1").fetchone()
    if not row:
        raise ValueError("Missing installed airline identity")
    profile = json.loads(row[0], object_pairs_hook=_unique)
    _require(isinstance(profile, dict), "installed profile")
    return True, profile


def resolve(path, airports, aircraft, ranks):
    """An unmarked database with application tables is a legacy installation."""
    if path.exists():
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as con:
            exists, stored = _stored(con)
        if exists:
            return validate(stored, airports, aircraft, ranks) if stored is not None else None
    source = path.with_name("airline_init.json")
    if not source.exists() and not source.is_symlink():
        return None
    if source.is_symlink() or not source.is_file() or source.stat().st_size > 256 * 1024:
        raise ValueError("Expected a local airline_init.json of at most 256 KiB")
    for name in ("settings.json", "profile.json", "profiles", "site.json", "fleet_custom.json", "booking.json",
                 "flight_state.pkl", "secret_key", "simbrief_api_key", "bot_secret", "hoppie_logon"):
        if path.with_name(name).exists():
            raise ValueError("Independent initialization requires a clean data directory")
    return validate(json.loads(source.read_text(encoding="utf-8"), object_pairs_hook=_unique), airports, aircraft, ranks)


def install(con, profile):
    """Check again inside the schema writer transaction, including on staged restores."""
    exists, stored = _stored(con)
    if exists and stored != profile:
        raise ValueError("Database belongs to a different installation profile")
    if not exists and profile is not None:
        con.execute("CREATE TABLE airline_initialization (id INTEGER PRIMARY KEY CHECK(id=1), profile TEXT NOT NULL)")
        con.execute("INSERT INTO airline_initialization VALUES (1, ?)", (json.dumps(profile),))


# Explicitly exclude registrations, operator copy, graphics and private SimBrief airframes.
TECHNICAL = frozenset("""name icao simbrief_type max_payload_lbs mtow_lbs range_nm min_rwy_ft cruise_ktas
    engines crew main_deck mach sim sim_model tailstrike_pitch fuel_burn_pph maint_per_bh ownership_per_bh
    cargo_volume_ft3 volume_source volume_provisional""".split())


def fleet(profile, catalog, defaults):
    result = {}
    for frame in profile.get("airframes", []):
        code = frame["type"]
        if code not in result:
            specs = {k: v for k, v in catalog[code].items() if k in TECHNICAL}
            result[code] = {**defaults, **specs, "registrations": []}
        result[code]["registrations"].append(frame["reg"])
    return result
