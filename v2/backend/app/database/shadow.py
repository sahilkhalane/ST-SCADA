"""Private one-shot job. Only read operations against V1. Emit aggregate evidence only."""

import asyncio
import json
import logging
import os
import sys
from collections import Counter

from pymongo import MongoClient

COLLECTIONS = (
    "sites",
    "users",
    "settings",
    "devices",
    "tags",
    "mimics",
    "images",
    "alarms",
    "ingest_log",
    "readings",
)


def report(event, **fields):
    print("ST2 " + json.dumps(dict(event=event, **fields), default=str), flush=True)


def inventory(src):
    names = src.list_collection_names()
    sizes = {}
    for name in COLLECTIONS:
        if name in names:
            try:
                stat = src.command("collStats", name, scale=1)
                sizes[name] = [stat["count"], stat["size"], stat["storageSize"]]
            except Exception:
                sizes[name] = [src[name].estimated_document_count(), None, None]
    report(
        "inventory",
        collections=sizes,
        extra_collections=len(set(names) - set(COLLECTIONS)),
    )
    if not all(k in names for k in ("sites", "users", "tags", "readings")):
        raise ValueError("Unexpected source")
    sites = {x["id"] for x in src.sites.find({}, {"id": 1})}
    devices = {
        x["id"]: x
        for x in src.devices.find({}, {"id": 1, "site_id": 1, "external_id": 1})
    }
    tags = {
        x["id"]: x
        for x in src.tags.find(
            {},
            {
                "id": 1,
                "device_id": 1,
                "site_id": 1,
                "param_name": 1,
                "scale": 1,
                "offset": 1,
                "last_update": 1,
            },
        )
    }

    def repeats(values):
        return sum(n - 1 for n in Counter(values).values())

    report(
        "relationships",
        sites=len(sites),
        devices=len(devices),
        tags=len(tags),
        orphan_devices=sum(d["site_id"] not in sites for d in devices.values()),
        orphan_tags=sum(
            devices.get(t["device_id"], {}).get("site_id") != t["site_id"]
            for t in tags.values()
        ),
        duplicate_devices=repeats(
            (d["site_id"], d["external_id"])
            for d in devices.values()
            if d.get("external_id")
        ),
        duplicate_mappings=repeats(
            (t["device_id"], t["param_name"])
            for t in tags.values()
            if t.get("param_name")
        ),
        sample_mapping_count=sum(
            t.get("param_name") == "Eleven"
            and devices.get(t["device_id"], {}).get("external_id") == "1"
            for t in tags.values()
        ),
        roles=dict(
            Counter(
                x.get("role")
                if x.get("role")
                in {
                    "super_admin",
                    "admin",
                    "client",
                    "plant_admin",
                    "operator",
                    "engineer",
                    "viewer",
                    "customer_admin",
                }
                else "other"
                for x in src.users.find({}, {"role": 1})
            )
        ),
    )
    for direction in (1, -1):
        row = src.readings.find_one({}, {"ts": 1}, sort=[("ts", direction)])
        if row:
            from app.services.timestamps import parse

            report("boundary", order=direction, ts=parse(row["ts"]))
    recent = list(
        src.ingest_log.find({}, {"accepted": 1, "errors": 1, "ts": 1})
        .sort("ts", -1)
        .limit(100)
    )
    report(
        "activity",
        requests=len(recent),
        accepted=sum(x.get("accepted", 0) for x in recent),
        errors=sum(x.get("errors", 0) for x in recent),
    )
    with src.client.start_session(snapshot=True) as session:
        src.sites.find_one({}, {"_id": 1}, session=session)
        src.readings.find_one({}, {"_id": 1}, session=session)
        report("snapshot_supported")


async def run():
    stage = os.environ.get("MIGRATION_STAGE", "inventory")
    report(
        "start",
        stage=stage
        if stage in {"inventory", "snapshot", "apply", "catchup", "check"}
        else "unknown",
    )
    with MongoClient(
        os.environ["MONGO_URL"],
        tz_aware=True,
        serverSelectionTimeoutMS=18000,
        appname="ST2-ReadOnly",
        retryWrites=False,
        compressors="zlib",
        zlibCompressionLevel=2,
    ) as client:
        source = client[os.environ["DB_NAME"]]
        if stage == "inventory":
            inventory(source)
        elif stage == "snapshot":
            from app.database.archive import snapshot

            await snapshot(source)
        elif stage in ("apply", "catchup", "check"):
            from app.database.catchup import catchup, check
            from app.database.db import engine

            if stage == "apply":
                from alembic import command
                from alembic.config import Config

                # Initialize only a target carrying the verified source manifest.
                from app.database.db import scalar
                from app.database.migrate import Frozen, migrate

                async with engine.begin() as c:
                    if not await scalar(
                        c, "select count(*)=10 from st_snapshot.manifest"
                    ):
                        raise ValueError("Missing input")
                await engine.dispose()
                await asyncio.to_thread(command.upgrade, Config("alembic.ini"), "head")
                await engine.dispose()
                async with engine.begin() as c:
                    frozen = await Frozen().load(c)
                report("dry_start")
                dry = await migrate(frozen)
                report("dry_rolled_back", counts=dry)
                result = await migrate(frozen, True)
                report("committed", counts=result)
            if stage != "check":
                await catchup(source)
            await check()
            await engine.dispose()
        else:
            raise ValueError("Unknown stage")
    report("complete")


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    try:
        asyncio.run(run())
    except Exception as exc:
        # Never log the exception text or the source document.
        tb = exc.__traceback__
        frames = []
        while tb:
            if (
                "/app/" in tb.tb_frame.f_code.co_filename
                and "site-packages" not in tb.tb_frame.f_code.co_filename
            ):
                frames.append(tb)
            tb = tb.tb_next
        tb = frames[-1] if frames else exc.__traceback__
        report(
            "stopped",
            trace=[
                (os.path.basename(x.tb_frame.f_code.co_filename), x.tb_lineno)
                for x in frames
            ][-5:],
            file=os.path.basename(tb.tb_frame.f_code.co_filename),
            errors=[(x["type"], x["loc"]) for x in exc.errors()][:3]
            if type(exc).__name__ == "ValidationError"
            else None,
            sqlstate=getattr(getattr(exc, "orig", None), "sqlstate", None),
            kind=type(exc).__name__,
            code=getattr(exc, "code", None),
            step=tb.tb_frame.f_code.co_name,
            line=tb.tb_lineno,
        )
        sys.exit(1)
