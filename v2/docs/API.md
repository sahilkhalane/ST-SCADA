# API and gateway migration

Use [the generated OpenAPI schema](openapi.json) or /api/docs on a running instance for the request models. All routes below use /api. Supply site_id as a query parameter for a specific factory unless it appears in the body or path. IDs are opaque strings. All timestamps are UTC on the wire. The client displays the personal timezone when selected and falls back to the factory timezone.

## Session and access

POST /auth/login takes JSON email and password. It sets an HttpOnly SameSite=Strict session cookie and returns user and token for bearer compatibility. Supply either the cookie or Authorization with a Bearer token. Sessions expire after 12 hours by default. POST /auth/logout revokes the current session. GET /auth/me checks it. Members of admin and super_admin have global scope. Plant admins and clients are restricted to their assignments. User updates invalidate that user's sessions. A 401 calls for authentication, 403 indicates permission failure, 404 an unavailable record, 409 a duplicate or stale revision, 422 invalid input and 429 rate limiting. Do not retry a configuration mutation blindly.

| Group | Contract |
|---|---|
| Administration | GET/POST /customers and /sites, PUT /customers/{id} and /sites/{id}, DELETE /sites/{id}, GET /sites/{id}/stats, POST /sites/{id}/purge. Purge accepts readings, alarms, active_too, ingest_log and optional before. Flags default to readings and cleared alarms only. |
| People | GET /users, POST /auth/register, PUT/DELETE /users/{id}. GET /audit?offset=0. GET /system and PUT /system?hours=12. |
| Devices and tags | GET/POST /devices and /tags. PUT/DELETE each resource by ID. GET /tags/{id}. Use full replacement configuration fields. GET /tags.csv exports the scoped template. POST /tags/import accepts CSV as text/plain. Import assigns new internal IDs and validates all rows in one transaction. |
| Measurements | GET /dashboard/summary, /sparks?ids=a,b and /tags/{id}/history. Use minutes or start and end. The optional points parameter asks for extrema per bucket. Statistics cover all valid samples. Missing-quality samples have null values. |
| Alarms | GET /alarms accepts filter=all, active, cleared, ack or unack, active_only, limit, offset. POST /alarms/{id}/ack accepts note. First acknowledgement wins. Escalation records the critical value and date on the initial event. |
| Diagrams | GET /mimics lists metadata. Editors can pass runtime=true to fetch published data. GET /mimics/{id} can take revision for editors. POST /mimics creates and PUT /mimics/{id} saves. Supply current revision for conflict detection and publish=true to release the draft. GET /mimics/{id}/versions returns history. DELETE /mimics/{id} removes all revisions. |
| Assets | POST /upload/image accepts site_id and data_url, returns id, url, width and height. GET /images/{id} requires access and supports private ETag revalidation. Prefer uploaded images to external links. |
| Reports | GET /reports with site_id, start, end, kind and fmt. Kinds are single with tag_id, matrix, hour, day, month, alarms, availability. Formats are json, csv, xlsx and pdf. preview=true limits JSON preview to 100 rows and includes the full count. GET /reports/all_tags retains the matrix JSON contract. |
| Diagnostics | GET /health checks the database and worker lock. GET /settings, /ingest/info and /ingest/log require engineering access and site_id. PUT /settings accepts simulator_enabled and scenario. |

## Phase 2 access contracts

- GET /auth/me returns effective permissions, factory IDs, optional screen IDs, preferences and account metadata. GET /sites supplies scoped navigation and branding. GET /monitor supplies display metadata without full connector configuration.
- GET /users accepts q, role, status, customer_id, site_id, sort, desc, page and size. With size set, the response contains items and total. Omitting size retains the original array contract. POST /auth/register is an authenticated administration operation. DELETE /users/{id} archives the identity.
- GET /users/{id}/history accepts login=true for login events and offset for pagination. GET /users/{id}/sessions lists opaque session IDs. DELETE the same path with session=ID to revoke one, or omit the parameter to revoke all. Use me for your own ID.
- PUT /me/profile, /me/preferences and /me/password change personal information, display options and the password. The password change requires the current password. PUT /users/{id} is an administrative replacement operation, including optional password reset.
- GET /roles returns modules, actions and permitted roles. Super Admins create custom roles through POST /roles and update or remove them through PUT or DELETE /roles/{name}. Permissions use module.action identifiers. GET /users/screens?site_id=SITE lists assignable screens.
- Report previews require reports.view. Downloads and full JSON exports require reports.export. Unbucketed trend history requires trends.export. User changes and role changes invalidate the affected sessions. See [Phase 2](PHASE-2.md) for site, screen and delegation rules.

## Migrate a gateway

1. Confirm the gateway's factory and exact external DeviceID. Register each parameter name, including its case, and verify scale and offset. Map a number to the engineering unit as raw × scale + offset. The stored result is rounded to four decimals. A scale of zero is honored.
2. A super admin issues a site credential with POST /ingest/keys/rotate?site_id=SITE. Save the response key immediately in a secret store. Rotation invalidates the previous key. Disable the simulator on that site before receiving gateway samples.
3. Use TLS and put the key in X-API-Key. POST /log and POST /ingest accept the same formats. Test on an isolated system. Example values are simulated. Replace the sample ID, time and parameters with the test fixture.

```bash
curl --fail-with-body "$BASE/api/log" -H "X-API-Key: $GATEWAY_KEY" -H 'Content-Type: application/json' \
  --data '{"DeviceID":"1","P1":"1305","P2":2004,"DT":"2026-02-15T00:00:00Z"}'
```

```json
{"readings":[{"DeviceId":1,"P1":"1305","Date":1771113600},{"device_id":"2","P8":53.5,"ts":1771113600000}]}
```

4. A bare object, readings object, readings array, BOM JSON, and form fields are recognized. Device aliases include DeviceID, deviceId, DeviceId and device_id. Timestamp keys are timestamp, DT, Date and ts. The parser accepts ISO, epoch seconds or milliseconds, slash and dash dates, and abbreviated or full month names. Day-first wins on ambiguity. Naive dates are UTC. Missing time uses receipt time. Invalid time also uses receipt time with a warning. A timestamp over five minutes ahead is rejected.
5. Check accepted, errors, warnings, duplicates and results in the response, even after HTTP 200. Errors may be per parameter. Replayed samples deduplicate by tag and exact timestamp. Resend the same timestamp for reliable deduplication. Older samples are recorded without rewinding current status. Review the site log for the last 50 posts and validation errors.
6. A legacy client may temporarily supply api_key in the query, api_key, ApiKey or apiKey in the top-level body, or POST /ingest/{key}. Avoid these in normal operation as URLs or payloads can leak into logs. Prefer a local authenticated relay for header-limited clients. Remove any upstream unauthenticated exposure and rotate the transition key.

## Live subscription

Connect to /api/ws?site_id=SITE&ids=ID1,ID2 using wss over the authenticated origin. Browser sessions use the cookie. Omitting ids selects all authorized signals for that site. Each envelope includes type, seq, ts, summary, values and removed. The first type is snapshot. Subsequent delta messages include changed readings and removed IDs. A heartbeat arrives at idle around every four seconds. A reading includes id, device_id, value, ts, source, status and quality. A stale, lost, blocked, offline or bad reading must never be rendered as a valid stopped state. The client reconnects after a sequence break or missed heartbeat, then replaces state from a fresh snapshot. Query history for any intervening samples. Devices continue to be acquired without viewers.
