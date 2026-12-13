"""Read-only Mongo source. Dry run performs the same PostgreSQL writes and validation, then rolls back."""

import argparse
import asyncio
import logging
import os
from itertools import islice

from pymongo import MongoClient
from sqlalchemy import text

from app.api.mimics import asset, decode, persist
from app.database.db import engine, js, now, run, scalar, uid
from app.database.partitions import create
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
    sim = bool(
        (source.settings.find_one({"id": "global"}) or {}).get(
            "simulator_enabled", False
        )
    )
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
    linked = {k[0] for k in assets}
    for image in source.images.find():
        if image["id"] not in linked:
            raw = (
                bytes(image["bytes"])
                if image.get("bytes")
                else decode(image["data_url"])
            )
            await asset(c, None, raw, image["id"])
            log.warning("Unassigned image quarantined %s", image["id"])
    require(
        await scalar(
            c, "select count(*) from assets where checksum<>encode(sha256(data),'hex')"
        )
        == 0,
        "Image checksum mismatch",
    )
    for r in source.alarms.find():
        s = r["site_id"]
        i = r["id"]
        require(
            s in sites and tags.get(r["tag_id"], s) == s, "Orphan or invalid alarm " + i
        )
        if r["tag_id"] not in tags:
            log.warning("Historical alarm references removed tag %s", i)
        await run(
            c,
            """insert into alarms(id,site_id,tag_id,tag_name,unit,ts,value,severity,message,active,cleared_at,equipment)
  values(:i,:s,:t,:n,:unit,:ts,:v,:sev,:m,:active,:clear,(select d.name from devices d join tags t on t.device_id=d.id where t.id=:t))""",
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
        if r.get("acknowledged"):
            await run(
                c,
                "insert into acknowledgements values(:i,:e,:ts,:n,(select id from users where email=:e))",
                i=i,
                e=r.get("ack_by"),
                ts=stamp(r, "ack_at") if r.get("ack_at") else None,
                n=r.get("ack_note"),
            )
    for r in source.ingest_log.find():
        # Global legacy logs can contain multiple customers or plaintext keys. Keep metadata only.
        await run(
            c,
            "insert into ingest_log(id,ts,status,accepted,errors,note) values(:i,:ts,:st,:n,:e,'Legacy log, payload retained in protected source')",
            i=r["id"],
            ts=stamp(r),
            st=r["status"],
            n=r.get("accepted"),
            e=r.get("errors"),
        )
    partitions = set()
    for batch in chunked(source.readings.find().batch_size(5000)):
        values = []
        for r in batch:
            require(
                tags.get(r["tag_id"]) == r["site_id"], "Orphan reading " + str(r["_id"])
            )
            ts = stamp(r)
            if (ts.year, ts.month) not in partitions:
                await create(c, ts, 1)
                partitions.add((ts.year, ts.month))
            values.append(
                dict(
                    s=r["site_id"],
                    t=r["tag_id"],
                    ts=ts,
                    v=r["value"],
                    status=r["status"],
                    i=str(r.get("id") or r["_id"]),
                )
            )
        await c.execute(
            text(
                "insert into readings(site_id,tag_id,ts,value,status,sample_id) values(:s,:t,:ts,:v,:status,:i)"
            ),
            values,
        )
    await run(
        c,
        """insert into latest(site_id,tag_id,ts,value,status,quality,source)
 select distinct on (tag_id) site_id,tag_id,ts,value,status,quality,source from readings order by tag_id,ts desc,sample_id desc
 on conflict(tag_id) do update set ts=excluded.ts,value=excluded.value,status=excluded.status,quality=excluded.quality where excluded.ts>latest.ts""",
    )
    actual = {}
    for k, n in counts.items():
        dest = k if k != "images" else "assets"
        actual[k] = await scalar(c, f"select count(*) from {dest}")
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
