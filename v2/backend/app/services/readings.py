import math

from app.alarms.engine import reconcile, status
from app.database.db import js, rows, run, now
from datetime import timedelta
from app.models.quality import Quality


def sample(t, raw, ts, source, quality="good"):
    quality = Quality(quality).value
    v = round(float(raw) * t["scale"] + t["offset"], 4) if quality == "good" else None
    if v is not None and not math.isfinite(v):
        raise ValueError("Invalid number")
    return dict(
        tag_id=t["id"],
        ts=ts,
        value=v,
        status=status(t, v) if v is not None else "unknown",
        source=source,
        quality=quality,
    )


async def record(c, s, items, tags):
    if not items:
        return []
    # Serialize same-factory ingestion. Old/backfilled samples never rewind state.
    await run(c, "update sites set rev=rev+1 where id=:s", s=s)
    accepted = await rows(
        c,
        """insert into readings(site_id,tag_id,ts,value,status,source,quality)
 select :s,r.* from jsonb_to_recordset(cast(:data as jsonb)) as r(tag_id text,ts timestamptz,value float8,status text,source text,quality text)
 on conflict do nothing returning tag_id,ts,value,status,source,quality""",
        s=s,
        data=js(items),
    )
    if not accepted:
        return []
    previous = {
        x["tag_id"]: x
        for x in await rows(
            c,
            "select tag_id,ts,source from latest where site_id=:s and tag_id=any(:ids)",
            s=s,
            ids=list({x["tag_id"] for x in accepted}),
        )
    }
    # V1 labelled local gateway times as UTC. A future legacy stamp must not
    # prevent the first current, factory-local sample after an approved cutover.
    future = now() + timedelta(minutes=5)
    fresh = sorted(
        [
            x
            for x in accepted
            if x["tag_id"] not in previous
            or x["ts"] > previous[x["tag_id"]]["ts"]
            or (
                previous[x["tag_id"]]["source"] == "legacy"
                and previous[x["tag_id"]]["ts"] > future
                and x["source"] == "gateway"
                and now() - timedelta(minutes=5) <= x["ts"] <= future
            )
        ],
        key=lambda x: x["ts"],
    )
    if fresh:
        current = {x["tag_id"]: x for x in fresh}
        await run(
            c,
            """insert into latest(site_id,tag_id,ts,value,status,source,quality)
 select :s,r.* from jsonb_to_recordset(cast(:data as jsonb)) as r(tag_id text,ts timestamptz,value float8,status text,source text,quality text)
 on conflict(tag_id) do update set ts=excluded.ts,value=excluded.value,status=excluded.status,source=excluded.source,quality=excluded.quality""",
            s=s,
            data=js(list(current.values())),
        )
        await reconcile(c, s, fresh, tags)
    return accepted
