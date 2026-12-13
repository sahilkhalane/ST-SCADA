# MongoDB rehearsal and cutover

The utility uses read operations on MongoDB. It requires an empty, separate PostgreSQL destination with revision 001 and no running worker. Never point the rehearsal at a production destination. Test on a frozen restore or read-only snapshot with a read-only Mongo account. Run the commands from backend in a Python 3.12 environment with the locked dependencies. Supply MONGO_URL, DB_NAME and DATABASE_URL as protected environment variables. Direct logs to a protected directory and keep secrets out of shell history.

1. Back up the source and target, verify the backups independently, capture collection counts and date bounds, and freeze writes to the snapshot. Do not run the demo initializer or normal Compose initialization against the migration target.
2. Create the destination database with its own owner. Run the migration and partition setup, then rehearse.

```bash
python -m alembic upgrade head
python -m app.database.partitions
python -m app.database.migrate --dry-run 2> migration-dry.log
```

3. Dry run executes the complete import and count verification in a PostgreSQL transaction, then rolls it back. Allow room for the data, indexes, transaction log and temporary files. Check the exit status and logs. Resolve orphans, duplicate device or parameter mappings, multiple active alarms, unsupported password hashes and corrupted assets on a controlled working copy. The implementation stops at the first blocking error. Collect another snapshot and repeat.
4. Capture a fresh consistent source for cutover. After approval from the installation owner, run the same process against an empty destination with --apply. Archive the count comparison and migration_receipts record.

```bash
python -m app.database.migrate --apply 2> migration-apply.log
```

5. Verify every customer's memberships and timezone, compare sample values at several times, open the published mimics, check image dimensions and opacity, and test representative legacy bcrypt logins. Compare alarm and acknowledgement counts. Map customer names to the correct organization before any sharing. Disable inherited simulator settings where necessary before starting the new worker. Provision fresh gateway keys. Start the new application only after those checks.
6. Roll back before traffic cutover by discarding the isolated candidate and retaining the original. An exception rolls back the target transaction. An applied destination refuses a second import. To rerun, use another empty database. After traffic cutover, pause ingestion, save the new readings and the gateway replay window, switch routing to the previous application and reconcile post-cutover samples under change control. Do not drop the original MongoDB collections. There is no automatic reverse synchronization.

## Mapping details

- Users keep IDs and bcrypt hashes. Legacy admin retains super-admin privileges. Legacy site_id becomes a user_sites row. Existing sites retain IDs. The original site customer string is normalized to a customer record by trimmed name. Customers with the same name require review. Missing timezone defaults to Asia/Kolkata.
- Devices, tags, alarm IDs, timestamps, current values and signal mappings are retained. Reading IDs or Mongo object IDs become sample_id to preserve same-time rows. Missing tag references abort reading migration. Historical alarm references to a removed tag are flagged and retained.
- Mimics become a published first revision. Widgets retain their original JSON including kind, label, top-left origin, size and tag_id. Embedded data URLs and legacy binary assets become site-bound images. Cross-factory reuse creates a separate asset ID for subsequent owners. SQL checks every SHA-256 checksum. Unreferenced assets remain quarantined without a site. External URLs are retained without contacting them and require manual availability and privacy review. PNG, JPEG, WebP, GIF and BMP are supported. Unsupported images block migration.
- Unscoped legacy ingest logs retain metadata only in the new database. Mixed-customer raw bodies stay in the protected source. Old session tokens and gateway keys are not transferred. Historical production data was not supplied for this implementation.
