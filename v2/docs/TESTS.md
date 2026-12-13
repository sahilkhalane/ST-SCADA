# Verification record

## Revision 003

The backend regression suite covers authorization, account security, ingestion and migration. The migration fixture exercises a frozen archive with an orphan reading, a no-op catch-up, duplicate field times, preserved bcrypt login, an alarm acknowledgement and a deliberately mismatched engineering sample. It uses a disposable standalone MongoDB with the snapshot context mocked. Live migration requires snapshot sessions and a change stream. Keep any customer-specific evidence outside this repository.

| Check | Result |
|---|---|
| Backend tests | 28 passed, including the MongoDB fixture |
| Frontend | Production build and three unit tests passed. Vite warned about chunk size |
| Chromium | Five journeys passed, including security settings, system health, gateway monitoring and audit filters |
| Production-mode loopback | TLS with a locally trusted temporary certificate, strict secure HTTP-only cookie, rejected foreign origin, WSS snapshot, health recovery after two interrupted idle connections and clean API shutdown |
| Database restore | PostgreSQL 16 dump restored to a separate synthetic database with 20 tags, 800 readings, one screen and one account |
| Docker Compose | [Hosted workflow](https://github.com/sahilkhalane/ST-SCADA/actions/runs/49154922427) built the stack, started the database, initialization, API, worker and web tier, checked login and backup, and restarted services |
| Performance | [Follow-up measurements](BENCHMARKS.md#phase-2-follow-up) cover live display, editor latency and historical queries |

These tests exclude a full-day soak, external certificate renewal, an actual production restore and physical gateway reconfiguration. Keep site acceptance separate from automated tests.

## Phase 2 regression run for revision 002

[Phase 2 test scope](PHASE-2.md#verification) covers 26 backend tests, 3 frontend unit tests and 4 browser tests. Ruff E4, E7, E9, F and I passed. The refreshed OpenAPI document has 53 HTTP paths. The build still emits Vite chunk size warnings and dependency annotation warnings.

## Original baseline

Run date 13 December 2026. All data and network endpoints used for development were isolated fixtures. No real plant, customer database, or physical controls were accessed.

| Check | Result | Coverage |
|---|---|---|
| Pytest | 21 passed | Authentication, revocation, scope, role restrictions, draft visibility and optimistic conflict, legacy timestamps, gateway ingestion, per-tag limits, acknowledgement and clearing, CSV import, reports, six scenarios, Modbus TCP and OPC UA emulators, Mongo copy and rollback |
| Vitest | 3 passed | Original widget dimensions and fallback canvas, subscriptions, right-angle routes, moving equipment ports |
| Playwright, production frontend | 3 passed in 28.6 s | Sign in, diagram and animation, instrument detail, trends, report generation, disconnect and snapshot recovery, sign out, create and bind symbols, connect, undo, redo, publish, runtime, reopen, restore draft, create factory/device/tag, gateway-to-screen conversion, acknowledgement, clear and persistent factory |
| Vite production build | Passed | Strict TypeScript and bundling. Vite reported two chunks above 500 kB and discarded two third-party annotation comments. |
| Ruff | Passed | E4, E7, E9, F and I checks on app, migrations and tests |
| OpenAPI export | Passed | 43 HTTP paths, plus the documented WebSocket |
| Database and restart | Passed | Alembic applied on fresh PostgreSQL. Repeated initialization and restart of API and worker retained 300 pressure samples with the same earliest timestamp and published diagram revision 2. History then increased to 435 samples. |
| Report completeness | Passed on synthetic range | 20,025 samples. Checked full matrix count, final sample, exact single average 10,013, CSV and Excel row counts, 100-row labeled previews, aggregate reports, PDF signature, trend peak preservation. |
| MongoDB dry run and apply | Passed on synthetic source | Both matched 2 users, 1 factory, 2 devices, 1,000 tags, 3 alarms and 5,000 readings. A separate fixture tested original image bytes and embedded data URLs, four legacy widget kinds, placement, darkness, bcrypt, legacy admin, original IDs, duplicate timestamps, acknowledgements, orphan failure, dry run rollback and nonempty target refusal. |
| Scope enforcement | Passed on tested paths | Foreign factory listings, configuration mutations, tag detail and history, summaries, sparklines, assets, alarms, acknowledgement, purge, reports, gateway info and activity, revisions and sockets denied. A requested foreign tag was excluded from the authorized socket snapshot. |
| Viewports | Captured and inspected | Overview tested for horizontal page overflow at 390 × 844, 768 × 1024, 1366 × 768, 1920 × 1080, 2560 × 1440 and 3840 × 2160. Dense tables and the process diagram have internal scrolling on small screens. |
| Containers | Partial | Compose configuration validated. Individual web and API images built with the executor CA temporarily mounted at dependency installation. A filesystem failure interrupted a subsequent API image build after the non-root file ownership change. Full Compose boot and final images remain unverified. |
| Workload | Mixed | [Performance report](BENCHMARKS.md) and raw samples in benchmarks. |

The test client emitted one deprecation warning concerning Starlette's current httpx integration. These results establish tested behavior only. No production migration, device commissioning, exhaustive permission audit, multi-day soak, backup restore drill, actual AWS installation or Windows host test was performed.

## Reproduce

Create a throwaway PostgreSQL database named scada_test on 127.0.0.1 with the same role as the isolated development database, with no other applications using it. The suite truncates the fixture tables there. Start an isolated, disposable MongoDB instance on 127.0.0.1 port 57017 for the migration fixture. Run with the locked dependencies and an unprivileged account. Set ADMIN_EMAIL, ADMIN_PASSWORD, DEMO=true, COOKIE_SECURE=false and DATABASE_URL for that disposable PostgreSQL database.

```bash
cd backend
source .venv/bin/activate
python -m alembic upgrade head
TEST_MONGO=1 python -m pytest -q
```

For UI tests start a separate fresh demo on port 3000 as described in OPERATIONS.md. E2E tests create and remove their own demonstration records. Export ADMIN_EMAIL and ADMIN_PASSWORD to the shell for Playwright only. Set CHROME to a local Chromium executable or use Playwright's installed browser. BASE_URL overrides the test target. Never use an operational environment.

```bash
cd frontend
npm ci
npm run build
npm test
npx playwright install chromium
npm run e2e
```

For production bundle tests run npx vite preview --host 127.0.0.1 --port 3100 after building, with the FastAPI server on port 8101. Set BASE_URL=http://127.0.0.1:3100 for the E2E process. Run node perf/screens.mjs with CHROME configured to regenerate the gallery from the isolated demo.
