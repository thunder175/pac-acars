"""Read-only Hoppie audit queries for the full staff communications center."""
from __future__ import annotations

import re

SOURCES = ("inbox", "ops", "printer")
MAX_PAGE_SIZE = 100


def audit_page(con, source="inbox", status="", callsign="", page=1, size=50):
    """Return a bounded, filtered page from existing journals, without changing them.

    The OPS journal has no stored callsign or text; the active printer may
    contain those details, but it is not a durable archive of filed flights.
    """
    if source not in SOURCES:
        raise ValueError("Unknown journal")
    if not isinstance(status, str) or not re.fullmatch(r"[a-z_]{0,24}", status):
        raise ValueError("Invalid status")
    if not isinstance(callsign, str) or not re.fullmatch(r"[A-Z0-9]{0,8}", callsign):
        raise ValueError("Invalid callsign")
    if not 1 <= page <= 10000 or not 1 <= size <= MAX_PAGE_SIZE:
        raise ValueError("Invalid page or page size")
    if callsign and source != "inbox":
        raise ValueError("Callsign filtering is available for inbound receipts only")
    queries = {
        "inbox": """SELECT CAST(id AS TEXT) AS ref, received_at AS at, updated_at,
            'PACLD' AS station, 'in' AS direction, sender AS callsign, kind,
            body, status, detail, pilot_id, booking_at FROM hoppie_inbox""",
        "ops": """SELECT uplink_id AS ref, updated_at AS at, updated_at,
            'PACOPS' AS station, 'out' AS direction, NULL AS callsign,
            event AS kind, NULL AS body, status, detail, pilot_id, booking_at
            FROM hoppie_oooi""",
        "printer": """SELECT json_extract(u.value,'$.id') AS ref,
            json_extract(u.value,'$.at') AS at, json_extract(u.value,'$.at') AS updated_at,
            json_extract(u.value,'$.from') AS station, 'out' AS direction,
            NULL AS callsign, json_extract(u.value,'$.kind') AS kind,
            json_extract(u.value,'$.text') AS body,
            CASE WHEN json_extract(u.value,'$.hoppie') IS NULL THEN 'printer'
                 WHEN json_extract(u.value,'$.hoppie')='sent' THEN 'sent'
                 WHEN lower(json_extract(u.value,'$.hoppie')) LIKE '%unconfirmed%' THEN 'unconfirmed'
                 ELSE 'other' END AS status,
            json_extract(u.value,'$.hoppie') AS detail, b.pilot_id,
            b.requested_at AS booking_at
            FROM bookings b JOIN json_each(CASE WHEN json_valid(b.data)
                 THEN json_extract(b.data,'$.uplinks') ELSE '[]' END) u
            WHERE u.type='object' AND json_extract(u.value,'$.from') IN ('PACLD','PACOPS')""",
    }
    sql = "SELECT * FROM (" + queries[source] + ") WHERE 1=1"
    args = []
    if status:
        sql += " AND status=?"
        args.append(status)
    if callsign:
        sql += " AND callsign=?"
        args.append(callsign)
    sql += " ORDER BY at DESC, ref DESC, pilot_id DESC, booking_at DESC LIMIT ? OFFSET ?"
    args.extend((size + 1, (page - 1) * size))
    rows = [dict(row) for row in con.execute(sql, args)]
    return {"source": source, "page": page, "size": size,
            "has_more": len(rows) > size, "rows": rows[:size]}
