# Staff Hoppie Communications Center (read-only increment)

Base: reliability branch at dda0140 (upstream draft PR #158).

Open Management → Staff → Hoppie Communications Center — Audit. Expand the
panel to read saved records. Refresh does not contact Hoppie. Full staff only;
scoped management roles are not granted access. The API is GET
/api/staff/hoppie/audit, with source (inbox, ops, printer), status, callsign
(inbox only), page (1–10000), size (1–100, default 50).

## What the data means

- PACLD inbox: retained inbound request receipts and processing outcomes.
  Unsupported or sensitive text was discarded by the reliability patch and
  cannot be reconstructed. Processed does not mean delivered to the CDU.
- PACOPS outcomes: durable OFF/IN acknowledgment result and original booking
  key, including after filing. Existing schema lacks callsign/full message.
  Displayed time is the last recorded update.
- Active flight printer: current booking uplinks from PACLD/PACOPS. These are
  not a permanent archive; the booking may be cleared or its printer trimmed.
  Legacy result strings not recognized as sent/unconfirmed are shown as other.
- Relay accepted means Hoppie accepted the submission, not aircraft receipt.
  Unknown results are not retried. Retention remains that of the base branch.
- Offset pages are snapshots of a changing journal; refresh to see new entries.
  Empty fields mean unavailable, not evidence that no message was sent.

No migration, credentials, new Hoppie requests, station names, or routing
changes are introduced in this increment.

## Offline validation

Run python tests/test_staff_hoppie_audit.py and the existing reliability suite.
Review the staff view in a local browser against seeded isolated data; verify
member/scoped-role denial, correct filtering, text-only message display and
clearing on navigation. Do not use production Hoppie credentials or live poll.

## Follow-on: two-way station control

Implement only after validating this increment and the reliability baseline.
The present PACLD watcher discards unsupported message bodies and does not
poll PACOPS. A real communications center requires explicit station routing,
bounded/redacted retention of staff-addressed TELEX, durable manual outbound
records with staff actor, idempotency and no blind retry, safe station
allowlisting and ownership/pacing, and operator review actions. Do not add
another poller that competes for an existing mailbox. Confirm station
authorization and retain the automatic loadsheet path independently.
