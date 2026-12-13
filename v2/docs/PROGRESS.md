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
