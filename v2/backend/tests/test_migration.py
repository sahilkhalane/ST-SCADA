import asyncio
import base64
import json
import os
import secrets

import bcrypt
import pytest
from pymongo import MongoClient
from test_workflows import picture

from app.database.catchup import sample_check
from app.database.db import engine, now, one, run, scalar
from app.database.migrate import migrate


@pytest.mark.skipif(
    os.getenv("TEST_MONGO") != "1", reason="Requires disposable loopback MongoDB"
)
def test_migration():
    assert engine.url.database == "scada_test" and engine.url.host == "127.0.0.1"
    mongo = MongoClient("mongodb://127.0.0.1:57017")
    src = mongo["fixture_" + secrets.token_hex(8)]
    ts = now()
    pw = secrets.token_urlsafe(20)
    src.sites.insert_one(dict(id="S", name="Plant", customer="Textiles"))
    src.users.insert_one(
        dict(
            id="u",
            name="Admin",
            role="admin",
            email="admin@example.com",
            site_id="S",
            password_hash=bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode(),
        )
    )
    src.devices.insert_one(dict(site_id="S", id="D", external_id="1", name="D"))
    src.tags.insert_one(
        dict(
            site_id="S", id="T", device_id="D", name="Temp", scale=0.01, param_name="P1"
        )
    )
    src.readings.insert_many(
        [
            dict(tag_id="T", site_id="S", ts=ts, value=n, status="normal")
            for n in [22, 23]
        ]
    )
    src.alarms.insert_one(
        dict(
            site_id="S",
            id="A",
            tag_id="T",
            tag_name="Temp",
            ts=ts,
            value=95,
            severity="warning",
            active=False,
            acknowledged=True,
            ack_by="operator",
            ack_at=ts,
        )
    )
    src.images.insert_one(
        dict(id="IMG", bytes=base64.b64decode(picture().split(",")[1]))
    )
    widgets = [
        dict(
            id=str(i),
            kind=k,
            x=i * 10,
            y=223,
            size=1.5,
            label="temp",
            tag_id="T",
            color="#ffffff",
        )
        for i, k in enumerate(["value", "indicator", "bar", "gauge"])
    ]
    for i, url in enumerate(["/api/images/IMG", picture()]):
        src.mimics.insert_one(
            dict(
                id=str(i),
                name="Panel",
                site_id="S",
                widgets=widgets,
                bg_width=1270,
                bg_height=890,
                bg_opacity=0.4,
                background_url=url,
            )
        )

    async def check():
        async with engine.begin() as c:
            await run(
                c, "truncate users,customers,audit_log,migration_receipts cascade"
            )
        await migrate(src)
        async with engine.begin() as c:
            assert not await scalar(c, "select count(*) from users")
        orphan = src.readings.insert_one(
            dict(tag_id="missing", site_id="S", ts=ts, value=1, status="normal")
        ).inserted_id
        with pytest.raises(ValueError, match="Orphan"):
            await migrate(src, True)
        await rehearse_archive(src)
        src.readings.delete_one({"_id": orphan})
        result = await migrate(src, True)
        assert (
            result["images"] == 2 and result["mimics"] == 2 and result["readings"] == 2
        )
        async with engine.begin() as c:
            r = await one(c, "select * from mimics where id='0'")
            assert r["published"]["widgets"] == widgets
            assert (
                r["draft"]["background_url"] == "/api/images/IMG"
                and r["draft"]["bg_opacity"] == 0.4
            )
            assert await scalar(c, "select count(*) from user_sites") == 1
            assert await scalar(c, "select ack_by from acknowledgements") == "operator"
            assert bcrypt.checkpw(
                pw.encode(),
                (await scalar(c, "select password_hash from users")).encode(),
            )
        sample_at = src.readings.find_one({})["ts"].isoformat()
        src.ingest_log.insert_one(
            dict(
                accepted=1,
                ts=ts,
                raw_body=json.dumps(
                    {"readings": {"DeviceID": "1", "DT": sample_at, "P1": "2200"}}
                ),
            )
        )
        async with engine.begin() as c:
            await sample_check(c, src, None)
            src.ingest_log.insert_one(
                dict(
                    accepted=1,
                    ts=ts,
                    raw_body="DeviceID=1&DT=" + sample_at + "&P1=3500",
                )
            )
            with pytest.raises(ValueError, match="Engineering verification"):
                await sample_check(c, src, None)
        with pytest.raises(ValueError, match="empty"):
            await migrate(src, True)
        await engine.dispose()

    asyncio.run(check())
    mongo.close()


async def rehearse_archive(src):
    """The disposable Mongo fixture has no replica set. Simulate only its snapshot context."""
    import hashlib
    import zlib
    from contextlib import nullcontext
    from unittest.mock import patch
    from bson import BSON
    from app.database.catchup import reconcile
    from app.database.migrate import Frozen, transfer
    from app.database.shadow import COLLECTIONS

    async with engine.connect() as c, c.begin() as tx:
        await run(c, "create schema st_snapshot")
        await run(
            c,
            "create table st_snapshot.blocks(name text,seq int,n int,payload bytea,sha text,primary key(name,seq))",
        )
        await run(
            c,
            "create table st_snapshot.manifest(name text primary key,n bigint,sha text)",
        )
        for name in COLLECTIONS:
            data = list(src[name].find())
            raw = b"".join(BSON.encode(x) for x in data)
            h = hashlib.sha256(raw).hexdigest()
            await run(
                c,
                "insert into st_snapshot.manifest values(:k,:n,:h)",
                k=name,
                n=len(data),
                h=h,
            )
            await run(
                c,
                "insert into st_snapshot.blocks values(:k,0,:n,:b,:h)",
                k=name,
                n=len(data),
                b=zlib.compress(raw),
                h=h,
            )
        frozen = await Frozen().load(c)
        await transfer(frozen, c)
        assert (
            await scalar(c, "select count(*) from st_snapshot.unassigned_readings") == 1
        )
        with patch.object(
            MongoClient, "start_session", lambda self, **kw: nullcontext(None)
        ):
            first = await reconcile(c, src)
            assert first["source"] == first["target"] == 3 and first["added"] == 0
        await tx.rollback()
