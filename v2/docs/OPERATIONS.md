# Installation and operations

Run commands from v2, or the extracted standalone archive root. Keep demo credentials and data separate from every other environment.

## Ubuntu Server

Use Ubuntu 22.04 or 24.04 with Docker Engine and the Compose v2 plugin installed from the [official Docker repository](https://docs.docker.com/engine/install/ubuntu/). Verify Docker access under the deployment account. Generate secrets once, keep them outside source control and never reuse this file for other factories or production.

```bash
docker version
docker compose version
umask 077
cp .env.example .env
openssl rand -hex 32
openssl rand -hex 24
nano .env
docker compose config -q
docker compose up --build -d
docker compose logs init
docker compose ps
curl -fsS http://localhost:3000/api/health
```

Set POSTGRES_PASSWORD to the first generated value, ADMIN_PASSWORD to the second and ADMIN_EMAIL to a valid mailbox. Compose builds the database URL from POSTGRES_PASSWORD. Leave DATABASE_URL blank for Compose. Keep DEMO=true and COOKIE_SECURE=false only for an isolated local HTTP demonstration. From a workstation one can use an SSH tunnel to loopback on the server. The default web port is 3000 and HTTP_PORT can override it. The database has no published port.

## Windows

Use Windows 11, WSL2 and [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/) in Linux container mode. In PowerShell 7, change to the folder containing compose.yaml. Store generated secrets in your password manager.

```powershell
Copy-Item .env.example .env
[Convert]::ToHexString([System.Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
[Convert]::ToHexString([System.Security.Cryptography.RandomNumberGenerator]::GetBytes(24))
notepad.exe .env
docker compose config -q
docker compose up --build -d
docker compose ps
Invoke-RestMethod http://localhost:3000/api/health
```

Use the same fields as Ubuntu. Open http://localhost:3000 and log in. For development, place the checkout in the WSL Linux filesystem and use the Linux commands below. The Python lock was resolved on Linux with Python 3.12. Native Windows Python requires a platform-specific resolution for uvloop. WSL2 or Docker avoids this issue.

## Native development on Linux or WSL2

Use a fresh private PostgreSQL 16 database named scada owned by a dedicated development user, Python 3.12, Node 24 and npm. Set DATABASE_URL in v2/.env to postgresql+asyncpg://USER:PASSWORD@127.0.0.1:5432/scada and configure the same admin and demo fields. Use a URL-safe password. Run the API, acquisition worker and Vite in separate terminals. Vite proxies /api including WebSockets to port 8101. Keep development ports isolated.

```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m alembic upgrade head
python -m app.database.partitions
python -m app.database.demo
python -m uvicorn app.main:app --port 8101 --no-access-log
```

```bash
cd backend
source .venv/bin/activate
python -m app.workers.acquisition
```

```bash
cd frontend
npm ci
npm run build
npm run dev
```

## Deployment review

1. On an isolated Ubuntu host or EC2 instance, use private subnets, restricted inbound TLS, encrypted volumes and tested backups. Restrict the application to trusted operators. No endpoint in this build requires access to factory control equipment.
2. Use DEMO=false for an empty installation, COOKIE_SECURE=true and the exact TLS origin in ALLOWED_ORIGINS, with no trailing slash. Leave READ_ENDPOINTS empty. Use a secret store and inject runtime configuration at launch. Do not bake .env into an image. Set session lifetime in System Settings. Avoid sending raw gateway keys to access logs or telemetry.
3. Place the loopback Nginx service behind a TLS terminator preserving Host and Upgrade. For an AWS ALB, bind the web service to a private target interface and limit its security group to the ALB. Set idle timeout above the socket heartbeat. Restrict /api/docs and /api/openapi.json at the edge. Use request and login rate limits at the perimeter. Backend limits are per process, and a proxy can combine client addresses. The supplied Nginx configuration disables access logging for legacy URL-key safety.
4. Use a least-privilege database account for the API and worker, a separate migration owner, and a TLS-enabled database URL. The local Compose example uses one bootstrap database account. For RDS, supply the external URL to each backend service and remove the local database dependency in a private deployment override. Provision schema first. Run one active acquisition worker. Provide separate ingress for authenticated gateways and restrict egress to explicitly reviewed simulator endpoints. The bundled connector clients use anonymous access and have only been tested with isolated emulators.
5. Check /api/health for database=1 and worker=true. Monitor site reception times separately. A held lock alone does not prove each endpoint has up-to-date data. Alert on missing readings, restart loops, disk growth, backup failures, high query latency and stale TLS certificates. Use docker compose logs api worker for diagnostics. Protect logs as customer data.
6. Run the partition command before each calendar year. It creates the current and following calendar years of monthly partitions in UTC. Data outside them lands in readings_default. Move any overlapping default rows to a staging table in a maintenance transaction before extending partitions. Verify counts before committing. There is no automatic retention policy. Estimate bytes per sample from pg_total_relation_size on active partitions and plan for 86.4 million samples per day at 1,000 Hz aggregate.

## Backup and restore

Create encrypted, access-restricted backups and keep the encryption key separately. The database includes image bytes, session hashes, account hashes, historical data and configuration. Keep deployment settings and keys in a separate protected backup. The example uses a container-side temporary path so binary output also survives PowerShell. Choose a unique backup filename.

```bash
docker compose exec -T db pg_dump -U postgres -d scada -Fc -f /tmp/scada-backup.dump
docker compose cp db:/tmp/scada-backup.dump ./scada-backup.dump
docker compose exec -T db pg_restore --list /tmp/scada-backup.dump
```

On an isolated recovery host with an empty, separately named destination, verify the checksum, then run the following. Do not restore over the live database.

```bash
docker compose cp ./scada-backup.dump db:/tmp/recovery.dump
docker compose exec -T db createdb -U postgres scada_restore
docker compose exec -T db pg_restore -U postgres -d scada_restore --exit-on-error --no-owner /tmp/recovery.dump
docker compose exec -T db psql -U postgres -d scada_restore -c "SELECT count(*), min(ts), max(ts) FROM readings"
```

Compare the counts, dates and asset checksums to the backup inventory. Invalidate restored sessions and rotate gateway keys in the recovery environment. Verify permissions, alarm notes, a historical matrix and the published screen before cutover. Retain the previous database for rollback. Avoid removing the data volume during upgrades. Schedule restore drills independently of backup success.

## Phase 2 settings and service checks

- Apply Alembic through revision 003 before running the API. Keep deployment secrets separate. Select a profile with `docker compose --env-file .env --env-file profiles/production config -q` and use the same flags for up. Development and testing have their own profiles. Use a distinct Compose project name and data volume for each environment. Production needs explicit HTTPS origins, secure cookies, DEMO=false and an external TLS endpoint forwarding WebSocket upgrades. Disable request-body and query-string logging at the edge. Set BUILD_VERSION to the release identifier.
- Set MFA_KEY from a securely generated Fernet key in the deployment secret store and preserve it separately from database backups. Synchronize clocks. Enroll under Personal Settings → Security and verify the next sign-in. The server rejects replayed codes. Losing the encryption key can lock out enrolled accounts. Maintain a separately secured recovery administrator.
- Only a platform administrator can change the system policy. Zero disables each retention period or backup schedule. A positive retention setting authorizes removal of expired records in batches of up to 10,000 per table per maintenance cycle. Review legal retention and restore capability before enabling. Calendar and session policies apply through the API.
- The worker writes a PostgreSQL custom dump to BACKUP_DIR, checks full decoding with pg_restore and renames it atomically before rotating older files. Use compatible client tools. Replicate backups to separately protected storage. Rehearse a full restore and verify assignments, image hashes, alarm counts, date bounds and representative reports. Railway volume backups are independent of the worker's last successful dump timestamp.
- Watch database space, WAL growth, pooled connections, worker lock, latest sample quality, reception intervals, backup age, error rates, CPU and resident memory. Alert on stale production sites even if service health is green. A process-local IP limiter supplements persisted account lockout. Apply a shared edge limit in a multi-replica deployment.
