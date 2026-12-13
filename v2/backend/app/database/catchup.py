"""Repeatable MongoDB snapshot catch-up. Mongo ObjectId is the V1 insertion cursor, never the field timestamp."""

from datetime import timedelta

from bson import ObjectId
from sqlalchemy import text

from app.database.db import engine, js, one, rows, run, scalar
from app.database.migrate import chunked, require, stamp
from app.database.shadow import report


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
