# Internal PAC evaluation guide

Use the private developmental-integration checkout. This work does not authorize release, submission or production changes. The starting point was `e8cb750`, including preferred technical stops, the dynamic fuel economy, outbound ACMI schema and airline display identity.

## Finding a control

Open **Management → Staff**. The [43-section inventory](staff-inventory.csv) maps old and new locations, access, endpoint families, controls and the extent of browser verification. Staff still uses two rows. Click a category for its first pending section or its first available section. Arrow keys move through either row. Home and End jump to the ends. Refresh retains the selected section. The former `site` identifier opens Airline rules.

| Category | Sections |
|---|---|
| Company | CEO desk, Fleet market, Complaints, Roles |
| Pilots | PIREP review, Applications, Transfer hours, Activity, Engagement, Roster, Pilot support view |
| Operations | Flight support, Hoppie Communications Center, Exceptions, Problem reports, Operations health, Network Dashboard, Usage, Events, Conflict zones |
| Cargo | Cargo campaigns, Relief missions, Cargo stock |
| Fleet | Airframes, Maintenance, Fleet types, Automated Operations, Partner photos |
| Economics | General economics, Fuel economy |
| Integrations | Online networks, Hoppie ACARS, SayIntentions.AI, Discord, Pagani Aviation Group, Interline Bridge |
| Website & Communications | Home page, News and NOTAMs, Email, Letters and links, Alliances |
| Administration | Airline rules, Backups & recovery |

The CEO desk, Fleet market and Roles remain CEO-only in Staff. Existing role-specific desks and server-side endpoint checks still apply. Dispatchers have scoped communications access. They cannot manage Hoppie credentials. Commercial, Operations and other scoped desks remain separate. The display identity foundation is read-only. Personal design preferences remain in Settings. ACMI supplies internal settings and schema with no Staff contract editor or settlement engine. No new ACMI charges apply.

Airline rules save each switch immediately. Review positioning, progression, dispatch, general rules and testing separately. Keep pilot ID reuse off outside isolated tests. Starting capital and the dedicated charter floor live in General economics. Only Fuel economy edits the benchmark. Automated Operations still owns aircraft repositioning, preferred stops, costs, utilization and history.

## Offline acceptance

Follow the [four-mode guide](fuel-economy.md). Manual remains the default. Existing sites keep their selected mode. Select Manual Regional, enter the staff benchmark, configure regions and preview the distribution before saving. Lookup uses the saved policy. Both variability switches start off. Unmapped regions follow the worldwide premium. Fixed prices take precedence. Returning to either indexed mode makes the preserved market cache available again.

For a reproducible simulation use USD 3 per US gallon, seed PAC, seven days, persistent −10% to +20% and temporary −5% to +5%. Set premiums to zero. In the order North America, Latin America and Caribbean, Europe, Middle East, Africa, Asia and Oceania, use 1.00, 1.05, 1.03, 0.89, 1.05, 0.97 and 0.97. These user-supplied illustrative factors are confined to tests. No live market observations were used.

On 14 December 2026 UTC all 6,294 catalogue prices matched a synthetic indexed benchmark of USD 3. Prices ranged from 2.29722912 to 3.91636911 with mean 3.16575719, median 3.16317741 and population standard deviation 0.29878122. Three unmapped stations used the worldwide rate. At KLAX the persistent component was +17.328575% and the temporary component moved from −1.278892% to +4.736363% the next week. Prices moved from 3.48149049 to 3.66194814. Changing only the first week's benchmark to USD 4 gave 4.64198732.

The resolver retains the SHA-256 characteristics and shares one period and price context across candidate routes. A lower bound takes regional minima, the worldwide rate and exact explicit airport prices. The route comparison matched 52 small-network cases covering 2,766 feasible paths and 13 preferred substitutions. The signed KABQ example kept its 50,087 USD operating cost and 453 USD wallet charge against the 48,348 USD KCOS reference after benchmark, mode, seed and period changes. Human filing used the filing week's price. Partner crew contracts remained fuel exempt. These are simulator checks.

## Save boundaries and credentials

A section loads only its own supporting data. The Staff overview remains shared. Home, letters and alliances post only their named fields. A SQLite immediate writer lock serializes read, merge and atomic file replacement across cooperating processes. Settings and site content are separate files. Independent fields survive overlapping saves. Two edits to the same field are last-writer-wins. There is no multi-file rollback transaction. The legacy manual price API and fuel CSRF check remain available.

Copy newly issued group and PRA credentials before saving again or leaving the panel. Stored values are omitted on subsequent reads. If a credential has been lost, coordinate replacement with the receiving service before confirming rotation. Rotation invalidates the previous credential. Other integrations retain their existing masked status. Hoppie configuration status indicates a saved code. It does not validate a live connection.

## Verification and recovery

Run `python tools/run_tests.py` with project dependencies and Chromium installed. Focused checks are `tests/test_manual_regional.py`, `tests/test_fuel_variability.py`, `tests/test_staff_sections.py` and `tests/test_fuel_browser.py`. The concurrency fixture saves 13 independent forms simultaneously and checks dispatcher denial and internal ACMI preservation. The browser exercise covers tab switching, site fields, fuel editing and lookup. The local evidence package includes additional actions, timings and five-width layout checks. Component opening does not certify every action against a live partner.

Before any separately authorized rollout, take a protected full backup in **Administration → Backups & recovery** and verify it on a disposable instance. Use matching website code and static assets. Restart application workers together. Confirm the saved mode, roles, preferred stops, pricing snapshots and ledger totals. No new schema or service is required for these changes.

Before downgrading, save ordinary Manual with a usable price, verify the mode, allow outstanding quotes to expire and take another full backup. Older software may reject `manual_regional`. The disposable rehearsal upgraded a populated baseline, restarted, restored a full backup with its safety copy and reopened the data under `e8cb750` after switching to Manual. Database integrity, an existing wallet entry and website fields survived. This covers that specific path only. If necessary, restore the matching pre-upgrade backup on a separate copy and reconcile later transactions before cutover. Restore replaces current data. Never test restore on production.
