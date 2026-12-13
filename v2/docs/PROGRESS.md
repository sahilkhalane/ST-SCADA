# Implementation log

1. Inventoried routes, role checks, client state, tests, dependencies, Mongo collections, image conventions and gateway formats in PARITY.md. Isolated new code in v2 on upgrade/st-scada-2.
2. Added Alembic 001, asynchronous SQLAlchemy connections, UTC schema, monthly partition manager and default catchall. Chose PostgreSQL alone pending benchmarks.
3. Implemented revocable sessions, legacy roles, customers, multi-site assignments, device and tag configuration, CSV, statistics and scoped manual purge.
4. Built per-factory gateway authentication, legacy normalization, independent simulation, opt-in read connectors, batched history and latest values, alarm transitions, scoped sockets and heartbeat recovery. Started 15-minute isolated Chromium instrumentation run.
5. Integrated the graphite navigation shell, site selection, status bar, live cards and virtualized table, tag inspection and process overview.
6. Added sticky selection, snapping and guides, move, resize, rotation, multi-select, layers, templates, local history, background imports, draft saves, revision restore and publish.
7. Registered editable SVG symbol families, animated state and flow, tag/fault/visibility bindings, routed connections and quality overrides in one Scene renderer.
8. Added alarm history, acknowledge and instrument navigation, ECharts trends, custom time ranges, full-range reports and file generation.
9. Connected the 51-object Boiler House & Steam Distribution screen, 20 simulated signals, scenario selector, and alarm strip.
10. Exercised synthetic migration, protocol emulators, report completeness, browser journeys, persistence, isolation and the stress harness. Added operations, API, operator and migration guides. After the Cloud root filesystem became read-only, recovered the source, recreated both disposable databases on temporary storage and re-ran the test suite. The last container rebuild could not complete.

## Phase 2

11. Added a forward-only revision 002 and account, role, organization, session and per-screen access checks. The current [Phase 2 guide](PHASE-2.md) supersedes the original role inventory.
12. Extended the application shell, account menu and administration pages. Added saved themes, dashboard layouts, default screens, a factory equipment tree and report branding.
13. Verified the upgrade on an isolated revision 001 preview. Compared both users, the assignment, four devices, twenty tags and one published mimic. Historical readings increased from 78,200 to 78,240 across the migration check. Archival with existing acknowledgements was exercised separately in the test database.

## Operations update

14. Added revision 003, security policy, optional authenticator enrollment, operational status, scoped audit filtering, acquisition diagnostics and scheduled backups.
15. Implemented a private verified snapshot and incremental import path. Keep the original source authoritative until approved handover. See [migration](MIGRATION.md) for safeguards and exceptions.
16. Improved feed scheduling, editor work per interaction and tag paging. Streamed single-tag and matrix CSV exports. XLSX, PDF and other report formats still materialize results. See [follow-up benchmarks](BENCHMARKS.md#phase-2-follow-up) and [verification](TESTS.md) for current performance and Docker evidence.

## Earlier limitations recorded before revision 003

- This is an engineering evaluation build. The supplied Git repository had no production dump, so 100% historical and visual parity with customer installations cannot be certified. Test an immutable, representative snapshot before migration. Verify site timezone, any same-name customers, orphaned records, retired tags, external backgrounds and nonstandard widgets manually.
- A 15-minute ten-page run missed the display p95 target. The editor met the target in isolation and exceeded it during a parallel browser test. The 24-hour result covers a single simulated tag at the API. Browser rendering of eight simultaneous full-day histories and prolonged operation remain to be profiled.
- The equipment catalog uses parameterized vector families. Some related vessels, rotating machines, valves, exchangers and measurement types share artwork. The designer supports primary, fault and visibility bindings and alarm colors, not a general logic language. Templates are local to the browser. Automatic connectors support one adjustable dogleg. Complex free routes use numeric point editing. Keyboard selection uses Shift-click or Select All. Validate custom labels and routing on the intended display.
- The large-table dashboard is virtualized. The configuration lists and symbol browser do not have server paging. Chart CSV and full report files currently materialize data in memory. Large, sparse all-tag exports, very wide PDFs and non-Latin PDF labels require site testing. Very high volumes may need a streaming export worker. The PDF check verified format, not page-by-page fidelity.
- The socket is a current-state feed. It can combine updates between polls. The live dashboard requests the full factory, with narrower runtime and trend subscriptions. Clients also refresh alarm metadata periodically. Schema changes by another operator can require a refresh. Designer templates remain local to a browser. Personal defaults and saved dashboard layouts persist in PostgreSQL. Desktop is recommended for engineering.
- Connector access is opt-in with a deployment allowlist. Only isolated protocol emulators were tested. There is no control path. A production security review, least-privilege provisioning, TLS and network segmentation, private restore rehearsal and sign-off on each target platform remain outstanding.
- Deployment packaging was partially verified. Docker image pulls and initial builds worked after supplying local trust at build time. The Cloud root disk later became read-only. The final Compose stack, Windows Docker Desktop, AWS and Ubuntu deployment were not run end-to-end.
