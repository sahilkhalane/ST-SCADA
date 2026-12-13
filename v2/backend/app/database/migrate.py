"""Read-only Mongo source. Dry run performs the same PostgreSQL writes and validation, then rolls back."""

import argparse
import asyncio
import logging
import hashlib
from fastapi import HTTPException
import os
from itertools import islice

from bson import ObjectId
from pymongo import MongoClient
from sqlalchemy import text

from app.api.mimics import asset, decode, persist
from app.database.db import engine, js, now, one, rows, run, scalar, uid
from app.database.partitions import create
from app.database.shadow import report
from app.repositories.config import site, store
from app.schemas.inputs import Device, Site, Tag
from app.services.timestamps import parse

log = logging.getLogger("migration")


def chunked(it, n=5000):
    it = iter(it)
    while block := list(islice(it, n)):
        yield block


def cleaned(cls, item):
    return cls.model_validate({k: v for k, v in item.items() if v is not None})


def stamp(item, name="ts"):
    return parse(item[name]) if item.get(name) else now()


def require(valid, what):
    if not valid:
        raise ValueError(what)


async def reading_batches(source, c):
    if isinstance(source, Frozen):
        from app.database.archive import blocks

        async for block in blocks(c, "readings"):
            yield block
    else:
        for batch in chunked(source.readings.find().batch_size(5000)):
            yield batch


class Documents(list):
    def count_documents(self, query):
        return len(self)

    def find(self):
        return iter(self)

    def find_one(self, query):
        return next(
            (x for x in self if all(x.get(k) == v for k, v in query.items())), None
        )


class Frozen:
    """Only configuration documents are held in memory. Stream readings from the checked archive."""

    def __getitem__(self, k):
        return getattr(self, k)

    async def load(self, c):
        from app.database.archive import COLLECTIONS, blocks

        for name in COLLECTIONS:
            if name == "readings":
                n = await scalar(
                    c, "select n from st_snapshot.manifest where name='readings'"
                )
                self.readings = Documents()
                self.readings.count_documents = lambda q, n=n: n
            else:
                docs = Documents()
                async for chunk in blocks(c, name):
                    docs.extend(chunk)
                setattr(self, name, docs)
        return self


async def transfer(source, c):
    counts = {
        k: source[k].count_documents({})
        for k in [
            "users",
            "sites",
            "devices",
            "tags",
            "alarms",
            "mimics",
            "images",
            "ingest_log",
            "readings",
        ]
    }
    log.info("Source counts %s", counts)
    require(
        not await scalar(
            c,
            "select exists(select 1 from users union all select 1 from sites union all select 1 from migration_receipts)",
        ),
        "Use an empty, separately migrated destination",
    )
    sites = set()
    devices = {}
    tags = {}
    assets = {}
    mirrors = 0
    stale_assignments = unbound = missing_assets = 0
    if isinstance(source, Frozen):
        all_sites = {x["id"] for x in source.sites}
        all_tags = {x["id"]: x.get("site_id") for x in source.tags}
        report(
            "preflight",
            missing_sites=sum(x.get("site_id") not in all_sites for x in source.mimics),
            stale_user_sites=sum(
                x.get("site_id") not in all_sites and bool(x.get("site_id"))
                for x in source.users
            ),
            missing_bindings=sum(
                bool(w.get("tag_id")) and w["tag_id"] not in all_tags
                for x in source.mimics
                for w in x.get("widgets", [])
            ),
            invalid_alarms=sum(
                x.get("site_id") not in all_sites for x in source.alarms
            ),
            historical_tags=sum(x.get("tag_id") not in all_tags for x in source.alarms),
            image_refs=sum(bool(x.get("background_url")) for x in source.mimics),
        )
    # A production import must never start simulated acquisition.
    sim = False
    for r in source.sites.find():
        i = r["id"]
        sites.add(i)
        await site(c, cleaned(Site, r), i)
        await run(
            c,
            "update sites set created_at=:ts where id=:i",
            ts=stamp(r, "created_at"),
            i=i,
        )
        await run(
            c, "update settings set simulator_enabled=:v where site_id=:i", v=sim, i=i
        )
    for u in source.users.find():
        require(
            u["password_hash"].startswith(("$2a$", "$2b$", "$2y$")),
            "Unsupported password hash for " + u["id"],
        )
        await run(
            c,
            "insert into users(id,name,email,password_hash,role,can_ack,created_at) values(:i,:n,:e,:h,:r,:a,:ts)",
            i=u["id"],
            n=u["name"],
            e=u["email"].lower(),
            h=u["password_hash"],
            r=u["role"],
            a=u.get("can_ack", True),
            ts=stamp(u, "created_at"),
        )
        for s in set(u.get("site_ids") or ([u["site_id"]] if u.get("site_id") else [])):
            if isinstance(source, Frozen) and s not in sites:
                # The archived BSON keeps the original reference. A missing factory cannot grant access.
                stale_assignments += 1
                continue
            require(s in sites, "Orphan user assignment " + u["id"])
            await run(c, "insert into user_sites values(:i,:s)", i=u["id"], s=s)
    await run(
        c,
        "update users u set customer_id=(select s.customer_id from sites s join user_sites us on us.site_id=s.id where us.user_id=u.id order by s.created_at,s.id limit 1) where role not in ('admin','super_admin')",
    )
    for table, model in [("devices", Device), ("tags", Tag)]:
        for r in source[table].find():
            s = r["site_id"]
            i = r["id"]
            require(s in sites, "Orphan " + table + " " + i)
            if table == "tags":
                require(devices.get(r["device_id"]) == s, "Orphan tag " + i)
                tags[i] = s
            else:
                devices[i] = s
            await store(c, cleaned(model, r), i)
            await run(
                c,
                f"update {table} set created_at=:ts where id=:i",
                ts=stamp(r, "created_at"),
                i=i,
            )
            if table == "tags" and r.get("current_value") is not None:
                await run(
                    c,
                    "insert into latest values(:s,:i,:ts,:v,:st,:quality,'legacy')",
                    s=s,
                    i=i,
                    ts=stamp(r, "last_update") if r.get("last_update") else parse(0),
                    v=r["current_value"],
                    st=r.get("current_status", "unknown"),
                    quality="good" if r.get("last_update") else "stale",
                )
    for m in source.mimics.find():
        s = m["site_id"]
        i = m["id"]
        require(s in sites, "Orphan mimic " + i)
        for w in m.get("widgets", []):
            if w.get("tag_id"):
                if isinstance(source, Frozen) and w["tag_id"] not in tags:
                    # Retain the exact binding as unavailable. Never substitute an unrelated signal.
                    unbound += 1
                    continue
                require(
                    tags.get(w["tag_id"]) == s,
                    "Orphan binding " + i + " / " + w["tag_id"],
                )
        doc = {
            k: v
            for k, v in m.items()
            if k not in ["_id", "id", "created_at", "updated_at"]
        }
        bg = doc.get("background_url") or ""
        if bg.startswith("data:"):
            doc["background_url"] = (await asset(c, s, decode(bg)))["url"]
            mirrors += 1
        elif bg.startswith("/api/images/"):
            old = bg[12:]
            if (old, s) not in assets:
                image = source.images.find_one({"id": old})
                require(image is not None, "Orphan image " + old)
                raw = (
                    bytes(image["bytes"])
                    if image.get("bytes")
                    else decode(image["data_url"])
                )
                shared = any(k[0] == old for k in assets)
                result = await asset(c, s, raw, None if shared else old)
                assets[old, s] = result["url"]
                mirrors += int(shared)
            doc["background_url"] = assets[old, s]
        elif bg:
            log.warning("External URL retained without fetching for %s", i)
        await persist(c, s, i, doc, "migration", True, True)
        await run(
            c,
            "update mimics set created_at=:a,updated_at=:b where id=:i",
            a=stamp(m, "created_at"),
            b=stamp(m, "updated_at"),
            i=i,
        )
    report(
        "references",
        unbound=unbound,
        missing_assets=missing_assets,
        unavailable_assignments=stale_assignments,
    )
    invalid_images = 0
    linked = {k[0] for k in assets}
    for image in source.images.find():
        if image["id"] not in linked:
            raw = (
                bytes(image["bytes"])
                if image.get("bytes")
                else decode(image["data_url"])
            )
            try:
                await asset(c, None, raw, image["id"])
            except HTTPException as exc:
                if exc.status_code != 422 or not isinstance(source, Frozen):
                    raise
                # Only unreferenced files can take this path. NULL ownership
                # ensures they are never served or offered as a background.
                await run(
                    c,
                    "insert into assets(id,site_id,mime,data,checksum) values(:id,null,'application/octet-stream',:data,:sha)",
                    id=image["id"],
                    data=raw,
                    sha=hashlib.sha256(raw).hexdigest(),
                )
                invalid_images += 1
            log.warning("Unassigned image quarantined %s", image["id"])
    require(
        await scalar(
            c, "select count(*) from assets where checksum<>encode(sha256(data),'hex')"
        )
        == 0,
        "Image checksum mismatch",
    )
    report(
        "images",
        linked=len(linked),
        quarantined=counts["images"] - len(linked),
        invalid=invalid_images,
    )
    acknowledged = 0
    alarm_rows, acks, events = [], [], []
    for r in source.alarms.find():
        s = r["site_id"]
        i = r["id"]
        require(
            s in sites and tags.get(r["tag_id"], s) == s, "Orphan or invalid alarm " + i
        )
        if r["tag_id"] not in tags:
            log.warning("Historical alarm references removed tag %s", i)
        alarm_rows.append(
            dict(
                i=i,
                s=s,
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
            acknowledged += 1
            acks.append(
                dict(
                    i=i,
                    e=r.get("ack_by"),
                    ts=stamp(r, "ack_at") if r.get("ack_at") else None,
                    n=r.get("ack_note"),
                )
            )
    for r in source.ingest_log.find():
        # Global legacy logs can contain multiple customers or plaintext keys. Keep metadata only.
        events.append(
            dict(
                i=r["id"],
                ts=stamp(r),
                st=r["status"],
                n=r.get("accepted"),
                e=r.get("errors"),
            )
        )
    if alarm_rows:
        await c.execute(
            text("""insert into alarms(id,site_id,tag_id,tag_name,unit,ts,value,severity,message,active,cleared_at,equipment)
  values(:i,:s,:t,:n,:unit,:ts,:v,:sev,:m,:active,:clear,(select d.name from devices d join tags t on t.device_id=d.id where t.id=:t))"""),
            alarm_rows,
        )
    if acks:
        await c.execute(
            text(
                "insert into acknowledgements values(:i,:e,:ts,:n,(select id from users where email=:e))"
            ),
            acks,
        )
    if events:
        await c.execute(
            text(
                "insert into ingest_log(id,ts,status,accepted,errors,note) values(:i,:ts,:st,:n,:e,'Legacy log, payload retained in protected source')"
            ),
            events,
        )
    require(
        acknowledged == await scalar(c, "select count(*) from acknowledgements"),
        "Acknowledgement count mismatch",
    )
    for m in source.mimics.find():
        require(
            (
                await scalar(
                    c, "select published->'widgets' from mimics where id=:i", i=m["id"]
                )
            )
            == m.get("widgets"),
            "Widget mismatch",
        )
    for u in source.users.find():
        require(
            await scalar(
                c,
                "select password_hash=:h and role=:r from users where id=:i",
                i=u["id"],
                h=u["password_hash"],
                r=u["role"],
            ),
            "User mismatch",
        )
    report(
        "metadata_checked",
        acknowledgements=acknowledged,
        users=counts["users"],
        assets=counts["images"] + mirrors,
        mimics=counts["mimics"],
    )
    partitions = set()
    driver = (await c.get_raw_connection()).driver_connection
    # No invented devices, tags or memberships. Isolate unmapped history from live reads.
    if isinstance(source, Frozen):
        await run(
            c,
            "create table st_snapshot.unassigned_readings(site_id text,tag_id text,ts timestamptz,value float8,status text,sample_id text primary key)",
        )
    seen = archived = 0
    missing_tags = set()
    missing_sites = set()
    history = (
        "(select tag_id,ts,value from readings union all select tag_id,ts,value from st_snapshot.unassigned_readings) h"
        if isinstance(source, Frozen)
        else "readings"
    )
    latest_id = None
    lo = hi = None
    by_tag = {}
    async for batch in reading_batches(source, c):
        data, unassigned = [], []
        for r in batch:
            mapped = tags.get(r["tag_id"]) == r["site_id"]
            if not mapped:
                require(isinstance(source, Frozen), "Orphan reading")
                archived += 1
                missing_tags.add(r["tag_id"])
                if r["site_id"] not in sites:
                    missing_sites.add(r["site_id"])
            ts = stamp(r)
            if (ts.year, ts.month) not in partitions:
                await create(c, ts, 1)
                partitions.add((ts.year, ts.month))
            if isinstance(r["_id"], ObjectId) and (
                not latest_id or latest_id < r["_id"]
            ):
                latest_id = r["_id"]
            lo = min(lo or ts, ts)
            hi = max(hi or ts, ts)
            summary = by_tag.setdefault(r["tag_id"], [0, r["value"], r["value"], 0.0])
            summary[0] += 1
            summary[1] = min(summary[1], r["value"])
            summary[2] = max(summary[2], r["value"])
            summary[3] += r["value"]
            (data if mapped else unassigned).append(
                (
                    r["site_id"],
                    r["tag_id"],
                    ts,
                    r["value"],
                    r["status"],
                    str(r.get("id") or r["_id"]),
                )
            )
        await driver.copy_records_to_table(
            "readings",
            records=data,
            columns=["site_id", "tag_id", "ts", "value", "status", "sample_id"],
        )
        if unassigned:
            await driver.copy_records_to_table(
                "unassigned_readings", schema_name="st_snapshot", records=unassigned
            )
        seen += len(data) + len(unassigned)
        if seen % 600000 == 0:
            report("importing", count=seen)
    if latest_id:
        await run(
            c,
            "insert into migration_progress values('readings',:x,now()) on conflict(source) do update set cursor_id=:x,updated_at=now()",
            x=str(latest_id),
        )
    import math

    for group in await rows(
        c,
        f"select tag_id,count(*) n,min(value) lo,max(value) hi,sum(value) total from {history} group by tag_id",
    ):
        n, low, high, total = by_tag.pop(group["tag_id"])
        require(
            n == group["n"]
            and low == group["lo"]
            and high == group["hi"]
            and math.isclose(total, group["total"], rel_tol=1e-8, abs_tol=1e-5),
            "Engineering value mismatch",
        )
    require(
        not by_tag
        and await one(c, f"select min(ts) lo,max(ts) hi from {history}")
        == dict(lo=lo, hi=hi),
        "Reading range mismatch",
    )
    report(
        "values_checked",
        count=seen,
        first=lo,
        last=hi,
        unassigned=archived,
        missing_tags=len(missing_tags),
        missing_sites=len(missing_sites),
    )
    await run(
        c,
        """insert into latest(site_id,tag_id,ts,value,status,quality,source)
 select t.site_id,t.id,x.ts,x.value,x.status,x.quality,x.source from tags t join lateral (select * from readings where tag_id=t.id order by ts desc,sample_id desc limit 1) x on true
 on conflict(tag_id) do update set ts=excluded.ts,value=excluded.value,status=excluded.status,quality=excluded.quality where excluded.ts>latest.ts""",
    )
    actual = {}
    for k, n in counts.items():
        dest = k if k != "images" else "assets"
        actual[k] = await scalar(
            c, f"select count(*) from {history if k == 'readings' else dest}"
        )
        require(
            actual[k] == n + (mirrors if k == "images" else 0), "Count mismatch " + k
        )
    log.info("Validated destination %s, extracted or copied images %s", actual, mirrors)
    await run(
        c,
        "insert into migration_receipts(fingerprint,counts) values(:id,:counts)",
        id=uid(),
        counts=js(actual),
    )
    await run(
        c,
        "insert into audit_log(actor,action,resource) values('Migration','import V1',:r)",
        r=js(actual),
    )
    return actual


async def migrate(source, apply=False):
    async with engine.connect() as c, c.begin() as tx:
        require(
            await scalar(c, "select pg_try_advisory_xact_lock(479205)"),
            "Stop destination worker before migration",
        )
        result = await transfer(source, c)
        if not apply:
            await tx.rollback()
        log.info("Committed" if apply else "Dry run rolled back")
        return result


async def main():
    parser = argparse.ArgumentParser()
    flags = parser.add_mutually_exclusive_group()
    flags.add_argument("--apply", action="store_true")
    flags.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    try:
        with MongoClient(os.environ["MONGO_URL"], tz_aware=True) as client:
            await migrate(client[os.environ["DB_NAME"]], args.apply)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
