# SCADA Software — PRD

## Original problem statement
"Build a Scada Software with backend."

User clarifications (Feb 2026):
- Customizable per customer (mimic diagrams per site)
- Features: real-time monitoring, customizable mimic diagrams, alarms & alerts, historical trends & reports, read-only (no control), RBAC (Client/Factory owner + Admin)
- Demo random values for MVP; real PLC/Modbus/MQTT later via gateway → JSON ingest
- JWT auth
- Professional industrial dark theme

## Architecture
- Backend: FastAPI + MongoDB (motor) + APScheduler-style asyncio loop for simulator
- Auth: JWT (24h) via httpOnly cookie + Bearer header
- Frontend: React 19 + React Router 7 + Tailwind + Recharts + lucide-react + Sonner
- Realtime: 2s polling; future Phase 2: WebSockets / SSE

## Core requirements implemented
- [x] JWT auth (admin/client roles, RBAC at API + UI)
- [x] Site/Device/Tag CRUD (admin)
- [x] Real-time tag dashboard with live sparklines & status badges
- [x] Alarm engine: warning/critical thresholds, auto-clear, acknowledge
- [x] Historical trends (multi-window 5m/15m/1h/4h/12h)
- [x] Reports with CSV export
- [x] Customizable mimic diagrams: drag-drop editor with widget palette (value/gauge/indicator/bar), background image, properties panel; live viewer for clients
- [x] User management (admin only)
- [x] **Real-time gateway ingestion: POST /api/ingest with X-API-Key**
  - Maps DeviceID (external_id on device) → tag.param_name → applies scale/offset → updates tag and emits alarms
  - Supports single + batch payloads
  - Optional ISO timestamp per record
- [x] Simulator on/off toggle (admin) via PUT /api/settings

## Personas
- **Admin**: Configures sites, devices, tags (incl. P1..Pn mappings), mimic diagrams, users, gateway ingestion
- **Client (Factory Owner)**: Read-only access to their site's dashboards, mimics, alarms, trends, reports

## What's been implemented (date log)
- 2026-02-28: MVP — backend (auth, sites, devices, tags, alarms, mimics, simulator) + frontend (10 pages, industrial dark theme)
- 2026-02-28: Real-time gateway ingestion endpoint + admin Ingestion page + simulator toggle + scale/offset on tags

## Backlog
### P0
- WebSocket push instead of 2s polling (lower latency, less DB load)
- Per-tag historical retention policy & downsampling (e.g. 1d raw, 30d 1-min, 1y hourly)
### P1
- PDF reports + scheduled email reports
- Alarm escalation rules + Twilio/SMTP notifications
- Multi-mimic viewer with full-screen kiosk mode
- Trend page: multi-tag overlay, Y-axis range, statistics (min/max/avg)
### P2
- Mimic widget library: animated pipes, valves, motors, level tanks (SVG)
- Modbus/OPC-UA polling worker (server-side connector) as alternative to gateway-push
- Site map of devices with geo coordinates
- Audit log & user activity timeline

## [2026-07-12] Mimic section performance fix (P0)
- Root cause: `/api/upload/image` used to return the full base64 data URL, which then got persisted inside every mimic's `background_url` field. `GET /api/mimics` streamed all those base64 blobs (multi-MB per row) on every open of the Mimic section, freezing the UI.
- Fix (backend, `server.py`):
  1. `/api/upload/image` now decodes the data URL, stores raw bytes + mime in `db.images`, and returns a short reference: `/api/images/{id}`.
  2. New public endpoint `GET /api/images/{id}` serves the stored bytes with proper `Content-Type` (browser can use it as a CSS background). UUID makes the URL unguessable.
  3. Startup migration `migrate_mimic_background_images()` moves any existing base64 blobs from `mimics.background_url` into `db.images` and rewrites the field with a short URL. No image loss, no data deletion.
  4. `GET /api/mimics` list has a defensive strip to never emit `data:` blobs even if migration hasn't touched a row.
- Result: `/api/mimics` list dropped from multi-MB to ~2.7 KB. Detail request stays small (image loaded lazily by browser via `<div style="background:url(...)">`).
