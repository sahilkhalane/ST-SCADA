# Source inventory and parity checklist

Reference is sahilkhalane/ST-SCADA main at 86deeaeeab6cafd44cc033a3ecdd1e16fed74583. The original checkout remains alongside v2. This is a contract inventory. See PROGRESS and TESTS for implementation evidence and gaps.

The source uses React 19, CRACO, Router, Axios, Tailwind, shadcn components, local selection storage, Recharts and Sonner. FastAPI server.py uses Motor/MongoDB, bcrypt and a 24 h JWT in a cookie and browser storage. Startup sets up indexes, seeds accounts and simulation, rewrites the admin password and migrates inline images. The requirements also list unrelated AI, payment and AWS clients. The PRD predates the actual WebSocket, plant role, multi-site assignments and read connectors. Archived tests conflict about public ingestion. The source and the requested security rules take precedence.

| Screen and API | Existing behavior to carry forward | Change for v2 |
|---|---|---|
| /login and auth/login, me, logout | Email, password, protected redirects, current operator, sign out | Revocable opaque session, HttpOnly cookie or bearer. No password resetting on startup |
| AppShell and SiteSelector | Collapse preference, mobile drawer, time, role navigation, site remembered between views | One factory context. Include actual signal health |
| / and /dashboard, dashboard/summary | Tag, device, active and critical totals, online and per-severity counts, all tag cards, digital states, sparklines, changes | Shared snapshot, filters, detail, table and process overview |
| /mimics, /mimics/edit/:id, /mimics/view/:id | Site cards and backgrounds, create, delete, preview, fit to window. Value, indicator, bar, gauge. Drag, select, bind by tag_id, change kind, label, top-left x/y, size, color and remove | One SVG renderer, draft and published revisions. Use 1600 by 900 fallback. Original bg_opacity is darkness of overlay, so image opacity is one minus that number |
| /upload/image, /images/:id | URL or uploaded image, clear, natural width/height and opacity | Site-bound assets, authenticated reads, inline image extraction, validated raster uploads |
| /devices | Create, edit, delete with tags, PLC/Gateway/RTU/HMI, protocol, address, status, external ID, push or Modbus host/port/unit or OPC UA URL, interval | Site ownership fixed on edit, observed health separate from configured status |
| /tags and /tags/:id | List and filter, add/edit/delete, analog/digital, unit, limits, range, sine/walk/random/bool, Pn, scale and offset, holding/input/coil/discrete address/count, node ID | Reject ambiguous mappings and cross-site device links, CSV |
| /ingestion, settings, ingest/info, ingest/log | Simulator switch, copy endpoint and curl, single/batch help, registered devices, recent raw posts and errors | Per-site settings, redaction and scoped keys |
| POST /api/log, /api/ingest, /api/ingest/{key} | Bare or readings object/list, form, BOM or JSON regardless of content type, four device field spellings, exact parameter lookup, timestamp/DT/Date/ts, epoch s/ms, ISO plus eight patterns, errors alongside results | Require credentials even on legacy routes. Preserve raw × scale + offset and four decimals including zero scale. Track duplicates |
| /alarms, /alarms/:id/ack | Active or history, severity, message, time, acknowledgement by email and note. Strict outside-limit comparison, critical first, digital exempt, auto-clear on normal | Keep one open event, record escalation and separate acknowledgement. Enforce site and acknowledge grant |
| /trends and /tags/:id/history | Up to eight tags, time windows and custom dates, live refresh | ECharts, full-range statistics and extrema downsampling |
| /reports and /reports/all_tags | Single sample stats, time/value/status/unit, exact timestamp matrix, range presets, export CSV | Full export and additional reports |
| /sites, /sites/:id/stats and purge | Name/customer/location/description, create/edit/delete cascade. Stats, confirm manual purge by cutoff, reading and alarm flags, active opt-in | Ingestion logs also scoped. Customers normalized |
| /users, /auth/register | Create, optional password reset, role and multi-site edit, delete except self | Legacy admin equivalent to super admin. Backfill site_id |
| /api/ws, background service | Live values and alarms, reconnect, Modbus and OPC UA reads, 2s simulator | Authenticated snapshots and deltas, independent singleton acquisition |

All signed-in roles monitor their assigned sites. Clients see published diagrams and need acknowledgement permission. Plant admins additionally configure those sites' devices, tags, mimics and ingestion. Only super or legacy admin can create customers, edit sites, purge, manage users, see audit logs or administer system-wide settings. The original UI hides configuration for clients but multiple backend updates lack resource checks.

## Bottlenecks and failure modes

The old loop performs writes and alarm lookups per tag and sequential per-tag broadcasts, starts once per API process, and prunes readings older than a day. Connector tasks can overlap at the fastest device interval. Dashboard repeats full requests every five seconds, viewer reloads configuration and tags every eight, and every update scans the tag array. The socket is global and times out without a client heartbeat. History and matrix cap rows at 5,000 and 20,000. Original log purge can span all sites. Image UUIDs confer public access. Hard-coded seed passwords, wildcard CORS, token storage and no enforced gateway authentication require replacement. No production records were included in Git.

## Acceptance checklist

| Result | Workflow |
|---|---|
| [x] | Login, logout, role checks, site assignments, site selection and reconnect |
| [x] | Dashboard measurement inspection, simulator animation and scoped snapshots |
| [x] | Device and tag creation, mapping, conversion, duplicate rejection and bulk CSV import |
| [x] | Authenticated legacy-shaped ingestion, status, timestamps and scoped activity |
| [x] | Editable screens, tag binding, pipes, undo, redo, publication, runtime and draft restoration |
| [x] | Synthetic legacy images, original four widget kinds, bindings, sizes, placement and opacity |
| [x] | Alarm escalation, no duplicate active event, independent acknowledgement and return to normal |
| [x] | Single and matrix histories over 20,000 readings, aggregates, trend extrema and export checks |
| [x] | Scoped statistics, purge checks, administrative authorization and audit restrictions |
| [ ] | Full operator acceptance of all CRUD permutations, legacy customer diagrams and representative production records |
| [ ] | Sustained target performance on intended deployment hardware and native target host validation |

The v2 UI uses the original company mark and retains the source page routes. Client access to drafts, public image reads, public ingestion, admin password rewriting, broad purge operations, hard-coded demo credentials and automatic deletion of history were intentionally excluded. Full replacement bodies, factory-scoped settings, and snapshot/delta WebSocket envelopes change parts of the non-gateway API. See API.md for integration details.
