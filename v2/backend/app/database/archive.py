"""Consistent, immutable migration input in the independent target's private schema."""

import hashlib
import zlib
from bson import decode_iter
from bson.raw_bson import RawBSONDocument
from bson.codec_options import CodecOptions
from app.database.db import engine, run, scalar, rows
from app.database.shadow import COLLECTIONS, report


def verify(ok):
    if not ok:
        raise ValueError("Archive verification failed")


async def snapshot(src):
    # disallow accidentally running against an initialized application
    async with engine.begin() as c:
        verify(
            await scalar(
                c,
                "select pg_try_advisory_xact_lock(479205) and to_regclass('public.users') is null",
            )
        )
        await run(c, "create schema st_snapshot")
        await run(c, "revoke all on schema st_snapshot from public")
        await run(
            c,
            """create table st_snapshot.blocks(name text,seq int,n int,payload bytea,sha text,primary key(name,seq))""",
        )
        await run(
            c,
            """create table st_snapshot.manifest(name text primary key,n bigint,sha text,ts timestamptz default now())""",
        )
        with src.client.start_session(snapshot=True) as session:
            for name in COLLECTIONS:
                fields = None
                if name == "ingest_log":
                    fields = dict.fromkeys(
                        ["id", "ts", "accepted", "errors", "status"], 1
                    )
                if name == "settings":
                    fields = {"id": 1, "simulator_enabled": 1}
                collection = src[name].with_options(
                    codec_options=CodecOptions(document_class=RawBSONDocument)
                )
                cursor = collection.find(
                    {}, fields, session=session, batch_size=12000
                ).sort("_id", 1)
                digest = hashlib.sha256()
                count = seq = 0
                batch = []

                async def flush():
                    nonlocal count, seq
                    raw = b"".join(batch)
                    digest.update(raw)
                    await run(
                        c,
                        "insert into st_snapshot.blocks values(:k,:i,:n,:b,:h)",
                        k=name,
                        i=seq,
                        n=len(batch),
                        b=zlib.compress(raw, 2),
                        h=hashlib.sha256(raw).hexdigest(),
                    )
                    count += len(batch)
                    seq += 1
                    batch.clear()
                    if seq % 50 == 0:
                        report("progress", collection=name, copied=count)

                with cursor:
                    for doc in cursor:
                        batch.append(doc.raw)
                        if len(batch) >= (1 if name == "images" else 12000):
                            await flush()
                    if batch:
                        await flush()
                await run(
                    c,
                    "insert into st_snapshot.manifest(name,n,sha) values(:k,:n,:h)",
                    k=name,
                    n=count,
                    h=digest.hexdigest(),
                )
                report("snapshot", collection=name, count=count)
        verify(
            await scalar(c, "select n>0 from st_snapshot.manifest where name='users'")
        )
        verify(
            await scalar(c, "select n>0 from st_snapshot.manifest where name='sites'")
        )
    async with engine.begin() as c:
        for name in COLLECTIONS:
            async for _ in blocks(c, name):
                pass
        report(
            "backup_verified",
            bytes=await scalar(
                c, "select sum(octet_length(payload)) from st_snapshot.blocks"
            ),
        )


async def blocks(c, name):
    digest = hashlib.sha256()
    total = 0
    for row in await rows(
        c, "select seq,n,sha from st_snapshot.blocks where name=:k order by seq", k=name
    ):
        raw = zlib.decompress(
            await scalar(
                c,
                "select payload from st_snapshot.blocks where name=:k and seq=:i",
                k=name,
                i=row["seq"],
            )
        )
        verify(hashlib.sha256(raw).hexdigest() == row["sha"])
        digest.update(raw)
        docs = list(decode_iter(raw, codec_options=CodecOptions(tz_aware=True)))
        verify(len(docs) == row["n"])
        total += len(docs)
        yield docs
    verify(
        await scalar(
            c,
            "select n=:n and sha=:h from st_snapshot.manifest where name=:k",
            k=name,
            n=total,
            h=digest.hexdigest(),
        )
    )
