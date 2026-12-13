# ST-SCADA 2.0

Steam Tech Controls Pvt. Ltd. · Monitoring only · Engineering evaluation build

![Plant overview](docs/screenshots/overview.png)

This directory is a standalone upgrade. The original application remains in the parent project on the GitHub branch. No PLC write, equipment command, or setpoint operation is included. Start with an isolated demo database. A fresh demo includes an editable boiler house, four simulated devices, twenty tags, a published process screen and a mixed alarm scenario. Changing the demonstration scenario only changes synthetic samples.

## Phase 2

See the [upgrade guide and access model](docs/PHASE-2.md) before upgrading an existing database. Alembic revision 002 adds scoped roles, user profiles, session management, per-account preferences and customer branding. Revision 003 adds operational settings, MFA, audit context, gateway diagnostics and migration checkpoints. The original dark appearance remains the default.

## First start

Install Docker Engine with Compose v2 or Docker Desktop with Linux containers. Work from the directory containing this README and compose.yaml. Copy .env.example to .env. Set ADMIN_EMAIL to an operator email, ADMIN_PASSWORD to a unique 16–72 byte password and POSTGRES_PASSWORD to a separate, random 32-byte hexadecimal string. Keep the local demo on loopback. No credentials are shipped.

```sh
docker compose up -d --build
docker compose ps
docker compose logs init
```

Open [ST-SCADA](http://localhost:3000) and sign in with the configured administrator account. Allow about a minute for historical lines to fill. For a guided demonstration, use Overview → Process, click a measurement, select Open trends, then open Gateway Ingestion → Scenario. Switch to Normal monitoring to see active alarms clear. The database volume persists across restarts. The initial administrator is created only when no users exist.

## Guide

- [Installation, deployment, database operations and recovery](docs/OPERATIONS.md)
- [Factory onboarding, monitoring and mimic design](docs/OPERATOR.md)
- [HTTP and WebSocket contracts, gateway upgrade](docs/API.md)
- [Rehearsing MongoDB migration and rollback](docs/MIGRATION.md)
- [Original screen and permission inventory](docs/PARITY.md)
- [Implementation log and known gaps](docs/PROGRESS.md)
- [Test procedures and evidence](docs/TESTS.md)
- [Measured performance](docs/BENCHMARKS.md)
- [Screenshot gallery](docs/screenshots)

## Architecture

The Vite client uses strict TypeScript, React Router, TanStack Query, Zustand, React Hook Form and Zod, Tailwind, a typed version of the original shadcn button, Radix Dialog, Lucide, local Inter and IBM Plex Mono fonts, custom SVG and ECharts. The browser keeps short histories, renders current values from the socket, and fetches full configurations separately. Each diagram uses Scene and ObjectView in the designer, preview and runtime.

FastAPI serves scoped REST and WebSocket requests. SQLAlchemy Core with asyncpg runs parameterized PostgreSQL statements. Tables and constraints are defined in [revision 001](backend/migrations/versions/001_core.sql) and [revision 002](backend/migrations/versions/002_access.sql). Configuration JSON is separate from normalized factory and device relationships. Image bytes are stored once per asset. Draft and published versions are distinct. Historical timestamps are UTC with monthly partitions, a default partition and no automatic pruning. Reports use the factory timezone. Redis and TimescaleDB are omitted.

The acquisition process holds a PostgreSQL advisory lock. One owner schedules each factory simulator or read-only device connector independently of browser count. A separate FastAPI process accepts authenticated gateway posts. The same recording service applies engineering conversion, writes batches, updates latest state, and reconciles alarms in a transaction. Per-factory socket caches coalesce concurrent readers. A snapshot on reconnect restores current state. A socket is a live view, not a lossless historical event stream.

## Release status

The [latest verification](docs/TESTS.md) includes a full Compose smoke test and a 15-minute [performance rerun](docs/BENCHMARKS.md#phase-2-follow-up). Use the [migration guide](docs/MIGRATION.md) for a private PostgreSQL candidate. Confirm site permissions, missing tags, sender authentication, clock interpretation, production TLS, restore procedures and long-duration stability before switching any field traffic.
