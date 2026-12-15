# Installing an independent airline

One application process serves one airline. The installer owns the initial operational profile.
Staff retain the existing controls for operating rules, fleet edits, profile text and integrations.
An existing PAC site requires no file or configuration change.

## First run

1. Give the new service its own empty, private, persistent directory and set
   `PAC_DATA_DIR` to its absolute path for every web and worker process. Install the normal
   requirements. Use a separate environment, hostname and backup destination. Never clone
   another site's database, settings, secret files, credentials, uploads or pilot records.
2. Before starting **any** process that imports the application, put a UTF-8
   `airline_init.json` in that directory. A missing file selects PAC on a fresh database.
   The [synthetic example](../tests/fixtures/independent_airline.json) lives outside discovery.
   For an empty airline use the following example.

   ```json
   {
     "version": 1,
     "name": "Example Freight",
     "pilot_prefix": "EX",
     "founder_number": 41,
     "founder_name": "Sample Founder",
     "founder_rank": "Captain",
     "icao": "XFT",
     "callsign": "EXAMPLE",
     "hubs": ["KSEA", "KSFO"],
     "starting_capital": 0
   }
   ```
3. Start a single instance privately with `python app.py`. Keep the service inaccessible
   to outsiders until the owner completes the existing first-run password setup. Confirm
   the expected founder ID, staff and CEO access, headquarters, fleet, network and finances.
   A new pilot must still apply, receive approval and use a single-use sign-in link.
4. Configure the site's own contact details, server URL, [theme](theme-packages.md) and
   optional [public site](public-website.md) separately. Review integrations before enabling
   any. Back up the installation before normal use.

For CPX, obtain the owner's approved operating name, radio callsign, filing ICAO, pilot prefix
and first number, public founder name and rank, ordered bases and starting capital. Replace
every example value. Omit both optional collections unless the owner supplies actual aircraft
and sectors. Zero is a real financial choice. No CPX values are implied here.

## Version 1 contract

| Field | Rule and use |
| --- | --- |
| `version` | Integer 1. Unknown or duplicate keys, symlinks, files over 256 KiB and invalid inputs stop first startup. |
| `name`, `founder_name` | 1–80 characters starting with a word character. Word characters, spaces, periods, apostrophes and hyphens are allowed. Airline names also allow ampersands and parentheses. No surrounding whitespace. Use public display names only. |
| `pilot_prefix`, `founder_number` | 2–5 uppercase ASCII letters and an integer from 1 to 9999. Numbers are padded to at least four digits. EX0041 is followed by EX0042 under the normal historical high-water rule. The existing staff option to reuse IDs still applies. |
| `founder_rank` | Exact rank name from the standard rank list in va.py. The founder starts active, with the existing checkride waiver, staff access and CEO role. No password is supplied. |
| `icao`, `callsign` | Three uppercase ASCII letters for filing and generated flight numbers. Spoken callsign starts with an uppercase letter and allows uppercase ASCII letters, digits and spaces up to 24 characters. |
| `hubs` | 1–12 unique airport codes in the shared catalog. First is HQ and founder location. These are the founding operating, training and heavy maintenance bases. |
| `starting_capital` | Integer USD 0–1,000,000,000,000. Opening balance, never a recurring ledger entry. Normal expenses such as insurance still apply. |
| `airframes` | Optional list of objects such as `{"reg":"NT01EX","type":"B738F","base":"KSEA"}`. Unique registration of 2–12 uppercase letters, digits or hyphens starting with a letter or digit. Use a catalog type and a founding base. |
| `routes` | Optional list such as `[{"number":2401,"origin":"KSEA","destination":"KSFO"}]`. Unique integer 1000–5999, known airports, at least 150 nm and a seeded type meeting the normal route planner range requirement. The planner derives general freight and block time. Verify actual payload, runway and simulator suitability separately. |

## State, upgrades and recovery

* A database with application tables and no initialization marker follows legacy PAC
  behavior, even with a profile present. Legacy owner settings and historical IDs remain
  in place. Legacy PAC retains its zero-as-unset capital rule. The single-pilot PIREP backfill runs only when adding the pilot ID column.
  Initial founder, airframe, news and event inserts run on table creation. Emptying a table
  or adding an aircraft type to the reference catalog no longer creates replacement tails.
* On a clean independent install, SQLite stores the validated profile in
  `airline_initialization` in the schema transaction. A second writer checks the same
  identity under the writer lock. Later starts ignore the deployment file. Keep it as an
  offline record. Editing it cannot convert or reseed a site. Invalid stored identities
  stop startup. An installation that started with the wrong profile needs separate owner
  review and a fresh directory or a known-good restore.
* The snapshot defines founder ID, prefix, flight identity, core hubs and base catalog
  selections. The selected technical specs and scheduled offers are derived from the
  installed release. Staff fleet edits, opened hubs and proven routes continue through
  existing files and tables. Staff settings override initial defaults such as capital.
  A theme switch has no authority over these records.
* Preserve the SQLite database with an online SQLite backup and retain the matching
  private data directory, theme resources, environment and release. The application full
  backup carries the identity inside the database. Retain separately managed resources
  outside the zip. In-place restore checks the installed profile before replacing files.
  For disaster recovery, stop writers and restore a consistent backup into a separate
  private directory **before** starting the application. Check sign-in, historical counts,
  balances, aircraft and open bookings. Never run a pre-profile release against an
  independent database. Restore the matching release and backup together.

## Source inventory and remaining limits

| Classification | Disposition |
| --- | --- |
| Shared references | Airports, runways, geography, conflict zones, aircraft limits, load planning and ranking rules remain shared. The independent catalog uses a technical allowlist from data/fleet.json. Registrations, SimBrief custom IDs, artwork, division text and personal qualifications stay out. Add operator-specific SimBrief profiles through existing fleet controls. |
| Configurable operations | app.py, va.py, company, hubs, hotels, training, maintenance, dispatch, the ACARS handshake and the website use the installed identity. Scheduled flights, generated charters, relief, recovery and newly proven routes use the operator code. PAC retains its PAC website prefix, PGI filing default and PAGANI callsign. |
| PAC seeds | Independent sites omit bundled routes, missions, rotations, tours, crew contracts, partners, PRA freight, PAC stands, founder biography, announcements, events and Discord widget. PAC mission, job and urgent generators are inactive. Staff-created entries remain readable. Automatic group flights and persistent cargo stocking start off. Directional demand remains opt-in with the bundled policy. Existing cargo and finance records are never reset. |
| Historical compatibility | Cookies, token prefixes, protocol paths, ACARS edition names, internal IDs, waybill numbering and historical identifiers stay compatible. The 737 line checkride still requires a suitable type. No fleet means no dispatch until staff provide aircraft. |
| External services | No profile keys for passwords, hashes, tokens or service secrets. PAC-specific Hoppie stations are unavailable on independent sites. Leave PAC group/PRA, Bridge and Discord integrations off pending separate review of service identities, permissions and endpoints. Check host environment variables for inherited credentials. Desktop ACARS still defaults to its edition's site. Set the correct server before login or build with the intended PAC_SITE. |
| Deployment and presentation | PAC service units, Caddy, deployment paths, update sources, staging-copy scripts and backup destinations are site-specific examples. Never point staging refresh at another airline. Legacy manuals, help, awards, illustrative charter customers, some generated copy, print graphics, bot messages and desktop artwork can still mention PAC. Review these and the public theme before launch. |
