# Operator and engineering guide

See [Phase 2](PHASE-2.md) for current user management, organization setup, role permissions, appearance and preferences.

## Demonstration

1. On an isolated fresh demo, select Pune Plant 01. Overview shows the published Boiler House & Steam Distribution drawing and a row of pinned instruments. The Simulation badge identifies the scenario. Click any instrument for its value, equipment, unit, limits, current quality, last update and recent history.
2. Use Configure overview to select up to five pinned measurements and one published screen. Switch between Process, Cards and Table. Filter cards or table by tag, device or signal state. The browser saves layout preferences per user and factory. The factory selector persists across navigation.
3. Open Gateway Ingestion. Demonstrate Normal monitoring, Warning condition, Critical condition, Device 1 offline, Communication lost, then Data recovery. Mixed shows both warning and critical events. These predefined analog scenarios belong to the demonstration tags. On other simulated sites the selected tag patterns drive values. Scenario changes do not write to any machine.
4. Select an alarm to open its linked instrument. If there is no linked screen, the console opens the tag. Acknowledge with an operator note. An active condition only clears when a valid normal sample arrives. The event remembers peak escalation until clear. Restoring communications alone does not establish safe process conditions.
5. Trends supports up to eight signals, live windows, custom site-local ranges, a crosshair and wheel or slider zoom. Export a PNG of the visible plot or CSV of the full selected range. Reports offers interval statistics, all-tag matrices, alarm events and equipment availability. Availability is the fraction of the selected time with at least one valid device signal. It measures communication coverage, not mechanical uptime. Report previews identify the full row count separately from the visible rows.
6. On mobile, use the menu icon, scroll the wide process or data grid horizontally and select a reading to inspect it. Use desktop or a large tablet for engineering. Open View on a mimic and select Fullscreen for runtime. The alarm strip stays visible.

## Onboard a factory

1. As a Steam Tech Controls super admin, open Customers & Sites. Add the customer or verify its existing name. Add the factory, selecting the customer, description, location, IANA timezone and optional brand display name. Review the new entry before creating users. A new site starts with simulation off.
2. Select that factory in the top bar. Add a device under Devices with a unique external DeviceID, type, protocol, address and interval. Use connector none for pushed samples. Connection status reflects observed data. The saved status field is configuration metadata.
3. Add a tag under Tags. Choose the owning device, a unique parameter name such as P1, type, engineering unit, range, precision, scale, offset and ordered limits. The internal tag ID is generated. Digital values at or above 0.5 display as ON. Analog alarm checks use strict inequalities. A value exactly on a limit does not cross it. Digital tags are exempt from analog thresholds.
4. For batch creation, export the CSV template, remove existing rows, and enter new mappings for the selected factory. Use the existing device_id. Omit id or leave it blank. CSV import creates records and never updates existing tags. An invalid row or duplicate mapping rolls back the batch. Keep a separate JSON/database backup for round-trip ID preservation.
5. For an isolated simulation, enable the simulator for that site. For authenticated synthetic gateway tests, leave simulation off and follow [API.md](API.md). Confirm values, quality, timestamps and historical rows before giving users access.
6. Build and publish a mimic. Open Users to create a client or plant admin. Select only the required factory assignments and acknowledgement grant. Test a client login and verify the site list, published screens and reports. Super and legacy admins have global access. Avoid giving either role to a customer.
7. Review Audit Logs for changes. Stats & purge is permanent and requires confirmation. Default purge removes historical samples and cleared alarms, retaining active events. Select an explicit cutoff and verify a backup before using it. Removing a factory, device or tag can remove dependent history. Export or archive it first.

## Build a mimic

1. Open Mimic Designer → Create mimic. Name it and choose a resolution. To use a floor plan, upload a raster image and adjust opacity. The editor uses its natural dimensions. The saved background URL is a protected reference. JSON exports reference the asset and tag IDs, so moving a diagram to a different installation also requires those resources.
2. Search symbols and drag from the library, or click to place at the center. Click a tag in Tags to bind a selection or create a value box. Use Layers to select covered objects. Shift-click to select multiple objects. Drag to move, drag the square handle to resize, and use the round handle to rotate. Use the property panel for precise values. Select empty canvas space for canvas settings.
3. Assign the primary tag, optional digital fault tag and visibility tag. Adjust units, decimal places, colors, equipment ID and animation. A fault tag overrides the running appearance. An active visibility signal makes the object visible in runtime. No expression code is evaluated. Quality loss suppresses motion.
4. Select Connect and click two objects. The routed connection stays attached as objects move. Select the pipe via Layers to switch between horizontal and vertical routing, edit the bend and assign a flow tag. A custom pipe can also use editable local X and Y nodes. Keep consecutive nodes horizontal or vertical for square corners.
5. Use Group to move a selection together. Use the layer arrows to change order and the lock to prevent accidental edits. Save selection under Templates for reuse in this browser, account and site. Pan, mouse-wheel zoom and Zoom to fit change the working view only.
6. Drafts save after approximately 1.6 seconds without editing. Check Saved before leaving. Use Save to persist immediately. Preview uses the shared renderer. Publish updates the client-visible revision. Runtime displays the last published revision. Restore draft loads an older version without changing the published screen until Publish is selected. Export JSON before resolving a concurrent edit conflict.
7. The screen list supports duplication, editing and deletion. A duplicate starts as a new draft. Templates and clipboard content are local to the browser. Keep JSON exports and database backups for durable copies.

| Shortcut | Action |
|---|---|
| Ctrl or Command + S | Save draft |
| Ctrl or Command + Z, Shift + Z, Y | Undo or redo |
| Ctrl or Command + C, X, V, D | Copy, cut, paste or duplicate |
| Ctrl or Command + A, G, Shift + G | Select all, group or ungroup |
| Arrow keys, Shift + arrows | Move one or ten canvas pixels |
| Delete or Backspace | Remove selected unlocked objects |
| Escape | Clear selection and return to Select |
