# Website performance, Phase 1

Phase 1 reduces repeated startup and public dashboard work on the one-vCPU PAC web server. It keeps the existing Flask, Waitress, SQLite, Caddy, and mission worker deployment. It adds no dependencies, schema changes, indexes, services, or scheduled jobs. The existing API response bodies and operational rules are preserved.

## Response cache

| Representation | Scope | Maximum age |
| --- | --- | ---: |
| `GET /api/bootstrap` | One verified browser pilot and current Staff state, or a separate visitor snapshot | 10 s for a pilot, 60 s for a visitor |
| `GET /api/va/home` and `GET /api/va/board` | Shared public bodies | 10 s for a signed-in viewer, 60 s for a visitor |
| `GET /api/public/network` | Existing public aggregate, tied to the current database file | 300 s, unchanged |

The short response cache lives in the web application process. Flask's existing authorization gate runs first. A personalized lookup uses the same authoritative account lookup as the bootstrap handler, including the current pilot and Staff state. The bootstrap response is private and non-cacheable by browsers and intermediaries. Requests using an Authorization header follow the normal route and API authentication path. The public handlers return equivalent bodies for visitors, ordinary pilots, full Staff, and scoped-role holders. The separate public network statistics cache keeps its existing behavior except for checking the database file identity.

The short cache admits successful JSON bodies. Application-marked partial responses, cache opt-outs, modified sessions, and explicit `Set-Cookie` responses bypass storage. Flask still controls normal session cookie refresh. Entries use monotonic expiration, opportunistic pruning, and least-recently-used eviction. Each process retains at most 500 entries, 32 MiB of serialized response bodies, and 512 bytes of query string per key. Long queries and oversized response bodies bypass storage. Bookkeeping and transient response buffers use additional memory. These caps protect request capacity and require no Staff configuration.

A public aggregate miss elects one publisher for that key. Up to four requests across the process can wait for the active publisher, each for at most 250 ms. The waiter can fall back to computing its own response when the elected build fails, becomes invalid, or exceeds the wait. Waiting does not hold the cache lock. Requests for other keys can calculate independently. Personalized bootstrap retains independent execution on concurrent misses.

## Invalidation and operational freshness

- Pilot preferences, paystub acknowledgment, and OFP watch state invalidate the affected pilot's bootstrap. The automatic SimBrief attachment also invalidates that pilot's bootstrap after the booking update.
- Booking, cancellations, PIREPs, maintenance, Staff administration, permissions, and airline settings keep conservative global invalidation. Unclassified mutation requests invalidate even if the response reports a failure.
- Usage events, session login and logout, and the existing high-frequency ACARS exclusions retain or reuse eligible cached values. Telemetry displayed on the public board continues to use its existing freshness window.
- Invalidation removes both stored responses and the publication rights of any affected in-flight builds. A request already executing can still complete with the data it had read. Later requests cannot consume that older computation from the cache.
- A standard backup restore replaces the SQLite database atomically. The response and existing network caches use the database device and inode to detect that replacement. The bootstrap key also includes the existing directional demand stamp and the mission worker's status file revision. The worker replaces its status file around generation, so a new bootstrap lookup observes the new published missions after the status update. There is a short gap between SQLite commit and status publication. A crash in that gap or an unmanaged external writer relies on the existing short TTL. No SQLite query runs solely to detect worker publication or a restore.

## Fleet display and housekeeping

The homepage counts the aircraft inventory already in SQLite, using the connection that reads its other aggregates. Availability, due maintenance, and reservation state do not affect that count. The homepage aggregate no longer drives fleet housekeeping. An inventory event such as a due aircraft delivery appears in the count after the existing authoritative upkeep path records it.

Fresh fleet status responses and bootstrap still run the existing overdue maintenance, AOG, company upkeep, and orphaned booking reconciliation. The reservation healer reads the same orphan predicate before attempting an update, then checks it again in the update to accommodate concurrent bookings. The existing grace period and write-side dispatch and reservation validation remain in place. Weekly payroll lookup finds unpaid eligible pilots in one set-based query per period and keeps the existing settlement calculation and final duplicate check. The synthetic query plan used the existing PIREP reporting index and the payroll run primary-key index.

The mission worker continues to publish mission offers. It calculates on a disposable snapshot and synchronizes a limited set of tables. Moving fleet, maintenance, or settlement housekeeping to that snapshot would require a separate authoritative execution and recovery design. Authoritative fleet reads continue to provide recovery when the worker is unavailable.

## Deployment and rollback

No deployment changes or manual steps are required. `PAC_SPEEDUP=0` and a service restart disable the short response cache and its browser asset headers. It does not revert the fleet and payroll query changes or disable the pre-existing public network statistics cache. A restart begins with empty short response snapshots. Reverting the feature commits restores the previous display and caching implementation without a database operation.

## Phase 0 findings

| Finding | Disposition |
| --- | --- |
| WP-01, invalidation and in-flight publication | Implemented for known pilot-only changes and global reset paths. Unclassified requests continue clearing all short snapshots. |
| WP-02, display-triggered upkeep | Removed upkeep from the homepage inventory count. Kept it on authoritative fleet paths and reduced work where an orphan candidate or unpaid pilot is absent. Deferred worker-owned upkeep. |
| WP-03, reference-data fetch | Deferred bootstrap restructuring and separate route data endpoints. |
| WP-04, startup and rendering order | Deferred frontend rendering and navigation changes. |
| WP-05, roster and Staff queries | Deferred Staff roster and permissions-aware summary batching. |
| WP-06, repeated aggregate work | Shared equivalent homepage and board results with bounded coalescing. Deferred other analytics and PIREP detail changes. |
| WP-07, cold directional catalogue | Retained existing daily catalogue preparation and cache validity rules. |
| WP-08, restore and worker freshness | Added database identity and worker publication revision. Unmanaged writers continue to use TTL freshness. |
| WP-09, authentication and telemetry | Kept request-time account validity and activity tracking. No scope changes to ACARS authentication. |
| WP-10, asset loading | Retained existing asset cache policy. Deferred first-load script and startup asset changes. |

## Performance validation

The matched harness adapts the Phase 0 probes to synthetic datasets at 1,000, 10,000, and 100,000 PIREPs. Each arm used one local Waitress server with 12 threads, pinned to one CPU, with the loopback clients on the same CPU. Each dataset used 1, 5, 10, and 25 concurrent clients. The harness exercised cold response caches, warm response caches, a navigation sequence, and a mixed sequence that makes and cancels a flight booking, sends ordinary authenticated ACARS telemetry, and files a synthetic PIREP through the existing application route. PIREP preparation occurs before the measured mixed wave. Both arms relax the release-signature, pilot-location, rank, type-rating, and required-airframe checks for the fixtures, and disable cargo order processing. The measured booking still explicitly reserves an aircraft.

Cold samples reset the short response cache after a reference-data warmup. The earlier full-profile run measured 5.1–8.3 s first loads with both directional demand and volumetric estimates enabled on Phase 1. Those measurements include profiler overhead. Scheduled catalogue preparation remains outside this change. The latency samples include Waitress queuing and loopback response delivery. This bench does not include Caddy, browser rendering, Internet latency, or production hardware and storage. Process peak RSS includes the in-process client instrumentation and accumulates over each dataset run. Operations have one or two samples per cell and show observed latencies with very limited statistical power.

The final baseline is upstream `45e1811`. Across 1,254 measured requests in each arm, both completed with zero HTTP failures, timeouts, or partial responses. The baseline recorded 5 caught SQLite lock errors and Phase 1 recorded 0. Aggregate builds fell from 254 to 97, overlapping duplicate builds from 162 to 39, and fleet housekeeping calls from 268 to 180. Serialized short-cache bodies peaked at 8.7 MB on the baseline and 8.6 MB on Phase 1.

### 25 concurrent clients

Latencies and counters below show baseline → Phase 1.

| PIREPs | Mode | Median, ms | p95, ms |
| --- | --- | --- | --- |
| 1,000 | Cold | 755.1 → 167.9 | 1,087.2 → 733.3 |
| 1,000 | Warm | 109.0 → 40.4 | 138.8 → 75.8 |
| 1,000 | Navigation | 236.8 → 208.0 | 1,160.3 → 972.3 |
| 1,000 | Mixed | 362.7 → 223.0 | 1,330.5 → 1,057.3 |
| 10,000 | Cold | 1,385.9 → 253.8 | 2,338.6 → 1,388.2 |
| 10,000 | Warm | 43.0 → 37.1 | 69.1 → 86.9 |
| 10,000 | Navigation | 279.9 → 265.3 | 2,691.8 → 1,725.9 |
| 10,000 | Mixed | 316.0 → 316.2 | 2,313.6 → 1,591.4 |
| 100,000 | Cold | 6,367.2 → 988.2 | 9,817.8 → 5,531.4 |
| 100,000 | Warm | 41.0 → 20.1 | 209.8 → 46.5 |
| 100,000 | Navigation | 851.9 → 677.2 | 12,435.3 → 8,586.1 |
| 100,000 | Mixed | 1,185.5 → 544.6 | 10,989.8 → 5,332.8 |

Navigation runs issued 50 cache-eligible requests out of 125 per dataset. Fleet counts below refer to upkeep invocations.

| PIREPs | Public aggregate builds | Overlapping duplicate builds | Fleet upkeep calls | Cache hits | SQL per request | Connections per request |
| --- | --- | --- | --- | --- | --- | --- |
| 1,000 | 16 → 4 | 10 → 2 | 17 → 9 | 25 → 37 | 48.8 → 17.6 | 4.22 → 3.65 |
| 10,000 | 16 → 3 | 12 → 1 | 17 → 9 | 25 → 38 | 63.6 → 17.5 | 4.22 → 3.62 |
| 100,000 | 21 → 10 | 15 → 8 | 18 → 9 | 20 → 31 | 61.7 → 18.1 | 4.39 → 3.83 |

| PIREPs | Mixed CPU, % of one core | Mixed request/s | Peak RSS, MiB |
| --- | --- | --- | --- |
| 1,000 | 96.1 → 96.9 | 40.7 → 36.9 | 246.0 → 221.2 |
| 10,000 | 93.9 → 94.9 | 28.0 → 25.7 | 282.2 → 246.6 |
| 100,000 | 93.1 → 92.6 | 6.5 → 8.3 | 320.4 → 282.3 |

The representative 10,000-PIREP run improved the 25-client cold, navigation, and mixed p95. On a warm bootstrap hit, Phase 1 spends one pilot lookup to evaluate current account status. Warm public aggregate hits add no SQL. Warm p95 at 10,000 PIREPs and 25 clients moved from 69.1 to 86.9 ms.

### Concurrent writes

The closed-loop mixed wave waits for each simulated pilot's preceding response before starting their next action. Changes in read latency can therefore shift when a write enters the Waitress queue. These observations describe the whole mixed load. Each PIREP and telemetry p95 is the worst of four samples per dataset.

| PIREPs | Operation | Samples per arm | Median, ms | p95, ms |
| --- | --- | --- | --- | --- |
| 1,000 | Booking or cancellation | 8 | 75.0 → 65.0 | 607.3 → 510.9 |
| 1,000 | PIREP | 4 | 232.7 → 387.0 | 394.4 → 1,057.3 |
| 1,000 | ACARS telemetry | 4 | 18.0 → 51.6 | 420.8 → 495.6 |
| 10,000 | Booking or cancellation | 8 | 85.6 → 79.6 | 825.7 → 544.5 |
| 10,000 | PIREP | 4 | 229.6 → 636.1 | 543.1 → 1,064.5 |
| 10,000 | ACARS telemetry | 4 | 51.3 → 27.8 | 816.6 → 1,520.7 |
| 100,000 | Booking or cancellation | 8 | 194.9 → 391.9 | 4,257.8 → 1,799.8 |
| 100,000 | PIREP | 4 | 728.1 → 2,434.0 | 2,350.4 → 4,622.1 |
| 100,000 | ACARS telemetry | 4 | 556.6 → 70.1 | 4,440.1 → 701.1 |

The 100,000-PIREP stress case retained multi-second queueing. Its 25-client mixed median changed from 1,186 ms to 545 ms and p95 from 10.99 s to 5.33 s. Small operation samples remain sensitive to request order. In an earlier full-profile run against `c16254c`, the closed-loop stress wave took several seconds longer to file some PIREPs, even as aggregate work fell. The results establish a one-CPU capacity limit at this stress scale.

### Invalidation checks

In all three datasets, an unrelated successful login evicted the baseline's warmed homepage response. Phase 1 retained it. Both versions evicted it after a Staff write returned 403. Usage and telemetry kept their cache behavior. The mixed booking, cancellation, and filing sequence still triggered three global invalidations per wave. Focused tests confirm a pilot settings or acknowledgment update evicts only that pilot's response and that an unclassified mutation which fails after writing invalidates affected snapshots.

### Fixed-offset write replay

The parallel replay from `45e1811` used separate connections targeting offsets of 20 ms for booking, 30 ms for telemetry, and 40 ms for PIREP filing after the view wave started. There were four repetitions for every dataset and viewer count. Both arms completed 1,668 requests with zero failures. These results capture the four samples for each operation with 25 concurrent viewers. In each row, p95 is the maximum of four observations.

| PIREPs | Operation | Median, ms | p95, ms |
| --- | --- | --- | --- |
| 1,000 | Booking | 846.0 → 720.1 | 1,271.2 → 1,024.2 |
| 1,000 | Cancellation | 148.3 → 59.0 | 519.3 → 246.1 |
| 1,000 | PIREP | 1,044.2 → 694.1 | 1,192.1 → 1,175.9 |
| 1,000 | ACARS telemetry | 787.9 → 217.4 | 1,047.4 → 247.7 |
| 10,000 | Booking | 2,032.3 → 1,234.3 | 2,791.2 → 1,683.8 |
| 10,000 | Cancellation | 171.4 → 274.1 | 1,162.6 → 834.2 |
| 10,000 | PIREP | 1,912.2 → 1,744.6 | 2,795.8 → 2,487.1 |
| 10,000 | ACARS telemetry | 1,620.1 → 529.0 | 2,436.8 → 544.3 |
| 100,000 | Booking | 7,762.8 → 5,105.2 | 9,578.7 → 5,530.0 |
| 100,000 | Cancellation | 37.5 → 111.2 | 149.4 → 180.6 |
| 100,000 | PIREP | 7,772.8 → 5,521.9 | 10,237.5 → 7,928.4 |
| 100,000 | ACARS telemetry | 5,970.4 → 1,527.6 | 8,325.0 → 1,775.7 |

Booking, PIREP filing, and telemetry improved at both representative dataset sizes in this replay. Cancellation slowed at 100,000 PIREPs in both replays, and PIREP tail latency rose at that scale in the earlier `c16254c` replay. PIREP tail latency also rose in the closed-loop waves on both baselines. The measured improvements support retaining the narrow changes. Sustained high-concurrency write latency remains a limitation.

### Reproducing and interpreting the measurements

The validation archive includes the Phase 0-derived Waitress harness, the fixed-offset runner, the raw JSON, and CSVs with all reporting cells and per-endpoint results. Run the scripts from the relevant Git checkout with PAC's existing requirements installed. Each invocation creates and removes a disposable staging data directory. Pass the dataset size, an output directory, and `--cpu` with one CPU allowed on the machine. The fixed-offset runner accepts `--fixed-overlap 4` to replay the parallel operations. Tests and benchmark runs used no production databases or Hoppie credentials.

### Regression verification

All 152 test files passed on the final `45e1811` integration, including seven Chromium suites. Coverage includes public response equivalence, pilot and bearer isolation, Staff and scoped roles, suspension and revocation, failed and in-flight invalidation, worker publication, database replacement, cache bounds and rollback, fleet reconciliation, maintenance, booking concurrency, PIREP filing, and ACARS.

The initial fork Chromium run surfaced a Hoppie fixture timing issue. Upstream's seeded outbound history could fall inside the three-second station send window when the first test submission arrived. An isolated control on upstream returned HTTP 429 with the fresh fixture and accepted the request after the fixture aged. The browser test now reuses its existing fixture-aging helper before the initial send. The production pacing rule stays in effect.
