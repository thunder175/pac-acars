# ULD-01C final closeout

The owner accepted the documented latency and concurrent memory risks for [PR #294](https://github.com/joemcf09/pac-acars/pull/294). The [acceptance report](acceptance.md) preserves the failed gates, benchmark results, and completed checks. The maintainer retains merge and deployment authority. Operational follow-up stays open under [issue #288](https://github.com/joemcf09/pac-acars/issues/288).

## Copy-ready PAC Roadmap entry

**ULD loading, classification and consolidation, ULD-01A through ULD-01C.3 — COMPLETE.** Acceptance covers the delivered capabilities below. Reference [the consolidated ULD-01B closeout](../uld-01b5/closeout.md) and its owner exception, [the ULD-01C.1 optimization report](../uld-01c/optimization.md), and [the ULD-01C.3 acceptance report](acceptance.md).

| Item | Status | Delivered capability and PR history |
|---|---|---|
| ULD-01A | COMPLETE | Whole-piece ULD loading architecture, [merged #263](https://github.com/joemcf09/pac-acars/pull/263) |
| ULD-01B | COMPLETE | Advanced consolidation, packing, and intact warehouse transfers, [merged #264](https://github.com/joemcf09/pac-acars/pull/264) |
| ULD-01B.1 | COMPLETE | Commodity classification corrections and Narita loading audit, [merged #277](https://github.com/joemcf09/pac-acars/pull/277) |
| ULD-01B.2 | COMPLETE | Electronics classification, delivered through [merged #281](https://github.com/joemcf09/pac-acars/pull/281). [#279](https://github.com/joemcf09/pac-acars/pull/279) is closed and superseded |
| ULD-01B.3 | COMPLETE | Interline custody-aware consolidation, delivered through #281 |
| ULD-01B.4 | COMPLETE | Special-handling audit and Staff UI, delivered through #281 |
| ULD-01B.5 | COMPLETE | Consolidated acceptance, [merged #281](https://github.com/joemcf09/pac-acars/pull/281), with its documented owner performance exception |
| ULD-01C | COMPLETE | Network-wide special-handling compatibility, [merged #292](https://github.com/joemcf09/pac-acars/pull/292) |
| ULD-01C.1 | COMPLETE | Compatibility performance optimization, delivered through #292 |
| ULD-01C.2 | COMPLETE | Native cargo classification completion, [#294](https://github.com/joemcf09/pac-acars/pull/294) |
| ULD-01C.3 | COMPLETE | Computational packing efficiency, #294, with its documented owner performance exception |

**Acceptance evidence.** All 679 native catalogue cases and 13 modeled aircraft were verified. Avoidable unresolved classifications fell from 106 to zero. The frozen oracle’s AWBs, cargo weights, ULD positions and tare were preserved. The position-limited VHHH–PANC fixture increased accepted freight from 147,210 lb to 267,858 lb. All 16 automatic allocation p95 comparisons passed, with latency 47–85% lower against matched upstream. In the special-handling fixture, full manifests fell from 640 to one and recursive copying fell by about 97%. Stocking and market ledgers matched, reservations and custody reconciled, and the Treasury difference was $0.00. The evidence head `f08c7ad` passed all five hosted checks. The server artifact passed all 19 isolated lifecycle checks.

In the twenty-user run, #294 reduced automatic Human p95 from 109.50 s to 18.51 s, manual Human p95 from 18.06 s to 7.11 s, maximum observed stocking completion from 261.75 s to 73.81 s, and total workload time from 494.19 s to 122.65 s. All three arms completed the same 362 measured operations with no request failures. The owner accepted the documented manual and final packing, concurrent latency and memory risks for #294. The failed gates remain recorded. Merge and production deployment are maintainer actions. Keep representative-host validation, ACARS and loadsheet tail latency, memory, worker contention and SQLite efficiency open under PAC-PERF and database modernization, including DB-03 where applicable. [Issue #288](https://github.com/joemcf09/pac-acars/issues/288)

## Post-deployment verification

After a maintainer-authorized deployment:

1. Record the deployed revision, confirm server startup and health, and confirm the first automatic stocking window completes. Compare cargo and worker logs with the pre-deployment baseline.
2. Preview a Human and an Otto loadsheet. Inspect newly generated native AWBs for explicit handling evidence and legitimate DG and NOTOC treatment. Spot-check VHHH–PANC for electronics consolidation and RCTP–PANC for CRT sharing, with weight, cube, position limits, AWB pieces and tare intact.
3. Check ACARS live-position refresh and checkpoint persistence during representative load. Record server CPU, web and worker process memory, request p95, and stocking and Otto queue completion.
4. Reconcile the existing reservations, manifest and partner custody records. Verify Treasury against the corresponding ledger, allowing for authorized movement after deployment. Check for duplicate or missing transactions.
5. Allow warehouse stock to refresh through normal flights, expiration and rollover. For any targeted addition, use [the station restock guide](../uld-01c2/owner-verification.md) and protect all reserved, manifested, transferred, airborne, settled and external cargo.
6. If startup fails, checkpoints or custody go missing, reconciliation diverges, or representative latency or memory becomes operationally unacceptable, preserve logs and evidence. Have the maintainer use the guarded release rollback, then recheck health, reservations, custody, checkpoints and Treasury.

[Private PAC Roadmap](https://github.com/users/thunder175/projects/2)
