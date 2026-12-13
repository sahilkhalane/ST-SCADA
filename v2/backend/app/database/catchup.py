"""Repeatable MongoDB snapshot catch-up. Mongo ObjectId is the V1 insertion cursor, never the field timestamp."""

from datetime import timedelta

from bson import ObjectId
from sqlalchemy import text

from app.database.db import engine, js, one, rows, run, scalar
from app.database.migrate import chunked, require, stamp
from app.database.shadow import report


async def access_check(c, source, session):
    """Verify the effective V2 read scope against V1 without creating sessions."""
    from app.core.security import ACCOUNT, FROM, identity
    from pydantic import EmailStr, TypeAdapter, ValidationError

    expected = {
        u["id"]: u
        for u in source.users.find(
            {},
            {"id": 1, "site_id": 1, "site_ids": 1, "role": 1, "email": 1, "can_ack": 1},
            session=session,
        )
    }
    actual = [identity(u) for u in await rows(c, ACCOUNT + FROM)]
    sites = {s["id"] for s in await rows(c, "select id from sites")}
    matching = no_scope = invalid = 0
    for account in actual:
        u = expected.get(account["id"])
        if not u:
            continue
        try:
            TypeAdapter(EmailStr).validate_python(u["email"])
        except ValidationError:
            invalid += 1
        platform = u["role"] in {"super_admin", "admin"}
        selected = set(
            u.get("site_ids") or ([u["site_id"]] if u.get("site_id") else [])
        )
        permitted = sites if platform else selected.intersection(sites)
        effective = (
            sites
            if account["role"] in {"super_admin", "admin"}
            else set(account["site_ids"])
        )
        no_scope += not effective
        matching += (
            permitted == effective
            and account["role"] == u["role"]
            and account["email"] == u["email"].lower()
        )
    report(
        "account_scope",
        source=len(expected),
        target=len(actual),
        matched=matching,
        without_access=no_scope,
        invalid_email=invalid,
    )
    require(len(expected) == len(actual) == matching, "Account scope has changed")


async def sample_check(c, source, session):
    """Recompute recent field samples in memory. Never retain the transport body."""
    import json
    from collections import defaultdict
    from statistics import median
    from urllib.parse import parse_qsl

    from app.api.ingestion import DEV, WHEN, field
    from app.repositories.config import configs
    from app.services.readings import sample
    from app.services.timestamps import parse

    mapped = defaultdict(list)
    for t in await configs(c, "tags"):
        if t["external_id"] and t["param_name"]:
            mapped[t["external_id"], t["param_name"]].append(t)
    original = {
        t["id"]: t
        for t in source.tags.find(
            {},
            {
                "id": 1,
                "unit": 1,
                "scale": 1,
                "offset": 1,
                "current_value": 1,
                "last_update": 1,
            },
            session=session,
        )
    }
    samples = []
    receipts = []
    skew = []
    skipped = 0
    requests = 0
    for item in (
        source.ingest_log.find(
            {"accepted": {"$gt": 0}}, {"raw_body": 1, "ts": 1}, session=session
        )
        .sort("ts", -1)
        .limit(100)
    ):
        requests += 1
        receipts.append(stamp(item))
        raw = item.get("raw_body") or ""
        try:
            payload = json.loads(raw)
        except ValueError:
            payload = dict(parse_qsl(raw))
        records = (
            payload.get("readings", payload) if isinstance(payload, dict) else payload
        )
        for record in records if isinstance(records, list) else [records]:
            if not isinstance(record, dict) or not field(record, WHEN):
                skipped += 1
                continue
            device = str(field(record, DEV)).strip()
            for key, value in record.items():
                matches = mapped.get((device, key), [])
                if len(matches) != 1:
                    continue
                t = matches[0]
                try:
                    # V1 stores timestamps without a zone as UTC. Preserve that convention for this comparison.
                    ts = parse(field(record, WHEN))
                    computed = sample(t, value, ts, "gateway")["value"]
                except (TypeError, ValueError, OverflowError):
                    skipped += 1
                    continue
                samples.append(dict(id=t["id"], ts=ts, value=computed))
                skew.append((ts - stamp(item)).total_seconds())
    matched = await scalar(
        c,
        """select count(*) from jsonb_to_recordset(cast(:s as jsonb)) a(id text,ts timestamptz,value float8)
        where exists (select from readings r where r.tag_id=a.id and r.ts=a.ts and r.value=a.value and source='legacy')""",
        s=js(samples),
    )
    tags = [t for group in mapped.values() for t in group]
    units = sum(
        t["id"] in original
        and (t.get("unit") or "") == (original[t["id"]].get("unit") or "")
        for t in tags
    )
    report(
        "field_samples",
        requests=requests,
        checked=len(samples),
        matched=matched,
        skipped=skipped,
        tags_tested=len({r["id"] for r in samples}),
        mapped_tags=len(tags),
        units_matched=units,
        conversion_matched=sum(
            t["id"] in original
            and t["scale"] == float(original[t["id"]].get("scale") or 1)
            and t["offset"] == float(original[t["id"]].get("offset") or 0)
            for t in tags
        ),
        latest_receipt=max(receipts, default=None),
        median_clock_offset_s=round(median(skew)) if skew else None,
    )
    require(matched == len(samples), "Engineering verification failed")
    return original


async def reconcile(c, source, full=False):
    require(
        await scalar(c, "select pg_try_advisory_xact_lock(479205)"),
        "Target worker must be stopped",
    )
    cursor = await scalar(
        c, "select cursor_id from migration_progress where source='readings' for update"
    )
    require(cursor and ObjectId.is_valid(cursor), "Missing import cursor")
    tags = {t["id"]: t["site_id"] for t in await rows(c, "select id,site_id from tags")}
    archived = await scalar(
        c, "select to_regclass('st_snapshot.unassigned_readings') is not null"
    )
    history = (
        "(select ts from readings where source='legacy' union all select ts from st_snapshot.unassigned_readings) h"
        if archived
        else "(select ts from readings where source='legacy') h"
    )
    # A delayed or restarted sender can insert an arbitrarily old process timestamp.
    # Overlap Mongo insertion time as well. Count mismatch triggers a complete idempotent scan.
    lower = ObjectId.from_datetime(
        ObjectId(cursor).generation_time - timedelta(minutes=15)
    )
    high = ObjectId(cursor)
    driver = (await c.get_raw_connection()).driver_connection
    await run(
        c,
        "create temporary table arriving(site_id text,tag_id text,ts timestamptz,value double precision,status text,sample_id text) on commit drop",
    )
    total = 0
    with source.client.start_session(snapshot=True) as session:

        async def read(condition):
            nonlocal high, total
            for batch in chunked(
                source.readings.find(condition, session=session)
                .sort("_id", 1)
                .batch_size(5000)
            ):
                records = []
                for r in batch:
                    if tags.get(r["tag_id"]) != r["site_id"]:
                        require(archived, "Invalid reading relationship")
                    high = max(high, r["_id"])
                    records.append(
                        (
                            r["site_id"],
                            r["tag_id"],
                            stamp(r),
                            r["value"],
                            r["status"],
                            str(r.get("id") or r["_id"]),
                        )
                    )
                await driver.copy_records_to_table("arriving", records=records)
                total += await scalar(
                    c,
                    """with added as (insert into readings(site_id,tag_id,ts,value,status,sample_id)
                    select a.* from arriving a join tags t on t.id=a.tag_id and t.site_id=a.site_id on conflict do nothing returning 1) select count(*) from added""",
                )
                if archived:
                    total += await scalar(
                        c,
                        """with added as (insert into st_snapshot.unassigned_readings select a.* from arriving a where not exists(select 1 from tags t where t.id=a.tag_id and t.site_id=a.site_id) on conflict do nothing returning 1) select count(*) from added""",
                    )
                await run(c, "truncate arriving")

        await read({} if full else {"_id": {"$gte": lower}})
        expected = source.readings.count_documents({}, hint="_id_", session=session)
        actual = await scalar(c, "select count(*) from " + history)
        if actual < expected and not full:
            await read({})
            actual = await scalar(c, "select count(*) from " + history)
        require(
            actual == expected, "History diverged, preserve both sources for review"
        )
        # Refresh alarm state & acknowledgements from this same point in time. Never prune old history.
        alarms = list(source.alarms.find({}, session=session))
        alarm_rows = []
        acks = []
        for r in alarms:
            alarm_rows.append(
                dict(
                    i=r["id"],
                    s=r["site_id"],
                    t=r["tag_id"],
                    n=r["tag_name"],
                    unit=r.get("unit", ""),
                    ts=stamp(r),
                    v=r["value"],
                    sev=r["severity"],
                    m=r.get("message"),
                    active=r["active"],
                    clear=stamp(r, "cleared_at") if r.get("cleared_at") else None,
                )
            )
            if r.get("acknowledged"):
                acks.append(
                    dict(
                        i=r["id"],
                        e=r.get("ack_by"),
                        ts=stamp(r, "ack_at") if r.get("ack_at") else None,
                        n=r.get("ack_note"),
                    )
                )
        if alarm_rows:
            await c.execute(
                text("""insert into alarms(id,site_id,tag_id,tag_name,unit,ts,value,severity,message,active,cleared_at,equipment)
            values(:i,:s,:t,:n,:unit,:ts,:v,:sev,:m,:active,:clear,(select d.name from devices d join tags t on t.device_id=d.id where t.id=:t))
            on conflict(id) do update set active=excluded.active,cleared_at=excluded.cleared_at where (alarms.active,alarms.cleared_at) is distinct from (excluded.active,excluded.cleared_at)"""),
                sorted(alarm_rows, key=lambda a: a["active"]),
            )
        if acks:
            await c.execute(
                text(
                    "insert into acknowledgements values(:i,:e,:ts,:n,(select id from users where email=:e)) on conflict do nothing"
                ),
                acks,
            )
        require(
            len(alarms) == await scalar(c, "select count(*) from alarms")
            and len(acks) == await scalar(c, "select count(*) from acknowledgements"),
            "Alarm reconciliation",
        )
        # No raw bodies or credentials leave the legacy store.
        logs = [
            dict(
                i=x["id"],
                ts=stamp(x),
                st=x["status"],
                n=x.get("accepted"),
                e=x.get("errors"),
            )
            for x in source.ingest_log.find(
                {},
                {"id": 1, "ts": 1, "status": 1, "accepted": 1, "errors": 1},
                session=session,
            )
        ]
        if logs:
            await c.execute(
                text(
                    "insert into ingest_log(id,ts,status,accepted,errors,note) values(:i,:ts,:st,:n,:e,'Legacy metadata') on conflict do nothing"
                ),
                logs,
            )
        await access_check(c, source, session)
        original = await sample_check(c, source, session)
    await run(
        c,
        """insert into latest(site_id,tag_id,ts,value,status,quality,source)
       select t.site_id,t.id,x.ts,x.value,x.status,x.quality,x.source from tags t join lateral
       (select * from readings where tag_id=t.id order by ts desc,sample_id desc limit 1) x on true
       on conflict(tag_id) do update set ts=excluded.ts,value=excluded.value,status=excluded.status,quality=excluded.quality,source=excluded.source where excluded.ts>=latest.ts""",
    )
    await run(
        c,
        "update migration_progress set cursor_id=:x,updated_at=clock_timestamp() where source='readings'",
        x=str(high),
    )
    from app.websocket.feed import values

    current = {
        t["id"]: t
        for site in await rows(c, "select id from sites")
        for t in await values(c, site["id"])
    }
    populated = [t for t in original.values() if t.get("current_value") is not None]
    deltas = [
        (current[t["id"]]["ts"] - stamp(t, "last_update")).total_seconds()
        for t in populated
        if t.get("last_update")
        and t["id"] in current
        and current[t["id"]]["ts"] is not None
    ]
    preserved = 0
    for t in populated:
        if not t.get("last_update"):
            continue
        preserved += await scalar(
            c,
            "select exists(select 1 from readings where tag_id=:i and ts=:ts and value=:v)",
            i=t["id"],
            ts=stamp(t, "last_update"),
            v=t["current_value"],
        )
    report(
        "timestamps",
        with_source_timestamp=len(deltas),
        exact_history=preserved,
        monitor_newer=sum(d > 0 for d in deltas),
        monitor_older=sum(d < 0 for d in deltas),
        max_difference_s=max(map(abs, deltas), default=0),
    )
    report(
        "source_monitor",
        populated=len(populated),
        matched=sum(
            t["id"] in current and t["current_value"] == current[t["id"]]["value"]
            for t in populated
        ),
        same_time=sum(
            t["id"] in current
            and t.get("last_update")
            and stamp(t, "last_update") == current[t["id"]]["ts"]
            or False
            for t in populated
        ),
        future=sum(t["quality"] == "bad" for t in current.values()),
    )
    summary = dict(
        added=total,
        source=expected,
        target=actual,
        alarms=len(alarms),
        acknowledgements=len(acks),
        **await one(c, "select min(ts) first,max(ts) last from " + history),
    )
    await run(
        c,
        "insert into audit_log(actor,action,resource) values('Migration','catch up',:r)",
        r=js(summary),
    )
    return summary


async def catchup(source):
    async with engine.begin() as c:
        summary = await reconcile(c, source)
    report("reconciled", **summary)


async def check():
    from app.repositories.config import configs
    from app.websocket.feed import values

    async with engine.begin() as c:
        for s in await rows(c, "select id from sites order by id"):
            data = await values(c, s["id"])
            tags = await configs(c, "tags", s["id"])
            ref = {x["id"]: x["current_value"] for x in tags}
            require(
                len(data) == len(tags)
                and all(x["value"] == ref[x["id"]] for x in data),
                "Monitor mismatch",
            )
            require(
                not await scalar(
                    c,
                    "select simulator_enabled from settings where site_id=:s",
                    s=s["id"],
                ),
                "Simulator enabled",
            )
            report(
                "monitor",
                tags=len(data),
                current=sum(x["value"] is not None for x in data),
                mimics=await scalar(
                    c,
                    "select count(*) from mimics where published is not null and site_id=:s",
                    s=s["id"],
                ),
            )
        report(
            "integrity",
            **await one(
                c,
                """select (select count(*) from customers) customers,(select count(*) from users) users,(select count(*) from user_sites) assignments,(select count(*) from assets where checksum=encode(sha256(data),'hex')) checked_images,(select count(*) from readings) readings,(select count(*) from tags where param_name='Eleven') mapped,(select count(*) from (select tag_id,ts from readings group by tag_id,ts having count(*)>1) d) same_time_groups""",
            ),
        )
