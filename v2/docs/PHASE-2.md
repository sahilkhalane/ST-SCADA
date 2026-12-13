# ST-SCADA 2.0 · Phase 2

This upgrade extends the existing monitoring application in v2. It uses the same FastAPI process, acquisition worker, PostgreSQL database and React/SVG renderer. The default appearance remains dark graphite. All screenshots and verification results below come from isolated simulation.

[Light overview](screenshots/light-dashboard.png) · [User directory](screenshots/user-directory.png) · [Roles and permissions](screenshots/role-matrix.png) · [Factory tree](screenshots/factory-tree.png) · [My settings](screenshots/personal-settings.png)

## Upgrade a revision 001 installation

1. Rehearse on a private restore. Follow [Operations](OPERATIONS.md) to take and validate a full PostgreSQL backup. Record the current application commit and keep the deployment secrets separate.
2. Inspect existing user assignments. A non-platform identity belongs to one customer. Revision 002 retains assignment rows and chooses the customer of the earliest created assigned factory, using the factory ID to break ties. Other customers' factories become inaccessible to that identity. Review these assignments and provision separate identities where needed.
3. Stop old API instances, web servers and workers before cutover. Use the existing database and environment configuration. Run the Compose init service, which upgrades Alembic to head, or run `python -m alembic upgrade head` from backend using the deployment virtual environment. Start the matching worker, API and frontend together.
4. Confirm revision 003, check a sample of existing readings and published screens, compare acknowledgement counts and sign in as each intended role. Review all legacy admin accounts. Legacy admin retains Super Admin authority.
5. For rollback, restore the pre-upgrade backup to a separate database and point the previous build at it. Retain the upgraded database for reconciliation. There is no destructive downgrade.

Use this query before upgrading to identify accounts to review.

```sql
select u.id, u.email, count(distinct s.customer_id) as customers
from users u join user_sites a on a.user_id=u.id join sites s on s.id=a.site_id
where u.role not in ('admin','super_admin')
group by u.id,u.email having count(distinct s.customer_id)>1;
```

## Manage people and permissions

Open **Users** to search names, email addresses and employee details. Filter by company, factory, role or status. Column headings sort results. The directory shows 15 accounts per page. Choose the history icon for activity, login attempts and active sessions. Use Edit to set status, a future suspension end, a new password, assignments or overrides. Suspension times in the editor use the browser's local clock. An elapsed suspension permits login again.

Archive ends all sessions and keeps the account, identity references and history. An archived email remains reserved. Site deletion and explicit history purge retain their separate destructive semantics. Self-archiving and self-demotion are blocked. The platform checks the active administrator count in a serialized transaction. Use My Profile and Security for personal changes.

| Role | Default scope |
|---|---|
| Super Admin and legacy admin | All customers. Reserved for authorized Steam Tech Controls personnel. Controls platform policy, role definitions, onboarding, account overrides and purge. |
| Customer Admin | Assigned company and factories. Can edit organization details, add factories within the organization and administer permitted staff. |
| Plant Admin | Assigned factories, engineering, gateway key rotation, and permitted staff. |
| Engineer | Device, tag and screen engineering, publishing and simulation configuration at assigned factories. |
| Operator | Monitoring, trends, permitted exports and alarm acknowledgement. |
| Viewer | Monitoring and report access without configuration or acknowledgement. |
| Client | Legacy monitoring access. Existing explicit acknowledgement grants remain effective. New clients default to acknowledgement off. |

**Roles & Permissions** lists the 17 modules and 10 actions. Duplicate a built-in role or create a custom role. Enable View on each module, then select actions used by its workflows. A custom role has no implicit platform authority. The server enforces permissions regardless of menu visibility. Backups and Diagnostics are reserved permission rows. There is no new interactive backup or diagnostics service. Deployment backups remain an operator procedure. The minimal health probe remains available.

A Super Admin can narrow a user's access to specific mimic IDs. An empty selection in restricted mode allows no screens. Leave the restriction off for all authorized screens. A restriction applies to draft and published views, history, images and changes. Separate dashboard, trend, alarm, device and tag permissions can authorize factory telemetry independently of a particular diagram. A screen-only live feed returns only the signals bound to accessible screens. Grant an independent monitoring module only when access to that module's data is intended.

Individual permission cells cycle through inheritance, allow and deny. The acknowledgement switch is an additional gate. A delegated administrator can manage non-administrative accounts within their customer, factories, screen scope and effective grants. Only Super Admin can configure individual overrides. All-sites access includes future factories. A delegated administrator cannot grant all-sites access from an explicit factory list.

Account edits revoke existing sessions. Custom role changes revoke sessions for assigned users. Changing your own password keeps the current session and revokes the others. Each API request and each live socket cycle checks the active identity. Revoking access cannot recall a previously downloaded file. No public registration or billing flow exists.

## Configure a customer

1. A Super Admin opens Customers & Sites → Customers → Add customer. Set a unique code, contact details, logo, title, accent and report text. An inactive customer cannot sign in or submit keyed gateway data. Existing history is preserved.
2. Add factories with their code, timezone, location, branding and gateway name. Each site's actual gateway association uses its existing site-bound key. Rotate that key under Gateway Ingestion. Factory reassignment across customers is blocked.
3. Set Department / area when editing a device. Open the device count from the factory list to browse areas, devices and tags. Click user counts to open the scoped directory. Assign users through Users.
4. Publish a mimic before selecting it as the factory default. A person's selected screen or saved factory dashboard can take precedence. Opening a draft requires designer rights.
5. Report headings and footers appear in previews and generated files. When either is enabled, CSV and XLSX exports contain extra text rows. Check downstream spreadsheet importers. Time buckets and generated files use the factory timezone.

## Personal settings

The top-right account menu includes My Profile, Personal Settings, Appearance, Notifications, Security, Active Sessions, Help and Documentation, and Sign out. The administrator manages the sign-in email. Users can update their own photo, name and mobile number. Choose a default factory to select a personal default published mimic. Choose Mimic Viewer as the landing page to open that screen directly.

Preferences are stored in PostgreSQL. The browser remembers the most recent theme for startup. Follow System tracks the device setting. Customer accents are adjusted for contrast. The overview, runtime, thumbnails and designer use theme-aware canvases and labels. Authored text colors, background images and equipment colors are preserved. Notifications controls the header indicator. The alarm strip remains visible to authorized staff. The personal clock changes display times. Designer templates remain local to the browser.

## Operations and security

Open System Settings for platform policy, backup intervals and system information. Use Customers & Sites to manage customer branding and factory defaults. Under Personal Settings → Security, set a password and enroll an authenticator app. A temporary password requires replacement during login. Active Sessions supports device revocation. Audit Logs offers scoped filters and CSV export. Gateway Ingestion shows per-factory statistics and sanitized recent activity. Production disables simulation. See [service checks](OPERATIONS.md#phase-2-settings-and-service-checks) and the [current verification record](TESTS.md).

## Verification of revision 002

The production bundle passed TypeScript checks and the three Vitest tests. Four Playwright journeys passed on an isolated Chromium instance, including provisioning a custom role and a restricted user, logging in from two browser contexts, recovering the selected light theme and default screen, and revoking both sessions. The three earlier journeys exercise monitoring, disconnect recovery, reports, designer publication, version restoration, onboarding, gateway mapping and alarms.

All 26 backend tests passed against disposable PostgreSQL data and a local MongoDB migration fixture. They include scope, delegation, protected administrators, suspension, archival and acknowledgement history, invalidated sockets, image restrictions and denied exports. The simulated preview upgrade preserved account, assignment, device, tag and diagram comparisons. A separate branding check verified the configured header and footer in CSV and XLSX and generated a PDF.

These checks do not certify performance, production tenant migration or real equipment. The prior latency issue and full container acceptance checks in [Progress](PROGRESS.md) remain open. Run the new browser test only against a disposable demonstration database. It intentionally retains an archived test account and the associated role.
