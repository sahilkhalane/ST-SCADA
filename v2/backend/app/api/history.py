import asyncio
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from app.core.access import require
from app.core.security import audit, auth, fail, owned, scope, signal_scope
from app.database.db import db, now, one, rows, run, scalar
from app.reports.export import export
from app.repositories.config import configs

router = APIRouter()
alarm_sql = """select a.*,b.ack_by,b.ack_at,b.ack_note,b.alarm_id is not null acknowledged,extract(epoch from coalesce(cleared_at,now())-ts)::float8 duration from alarms a left join acknowledgements b on a.id=b.alarm_id"""


@router.get("/alarms")
async def alarms(
    site_id: str,
    active_only: bool = False,
    limit: int = Query(200, ge=1, le=5000),
    offset: int = Query(0, ge=0),
    filter: Literal["all", "active", "cleared", "ack", "unack"] = "all",
    u=Depends(auth),
    c=Depends(db),
):
    require(u, "alarms.view")
    scope(u, site_id)
    extra = {
        "all": "",
        "active": " and active",
        "cleared": " and not active",
        "ack": " and alarm_id is not null",
        "unack": " and alarm_id is null",
    }
    return await rows(
        c,
        alarm_sql
        + " where site_id=:s"
        + extra["active" if active_only else filter]
        + " order by ts desc,id limit :n offset :o",
        s=site_id,
        n=limit,
        o=offset,
    )


class Ack(BaseModel):
    note: str = Field("", max_length=500)


@router.post("/alarms/{i}/ack")
async def acknowledge(i: str, b: Ack, u=Depends(auth), c=Depends(db)):
    if not u["can_ack"]:
        fail(403, "Acknowledgement not allowed")
    s = await owned(c, u, "alarms", i)
    await run(
        c,
        "insert into acknowledgements values(:i,:e,now(),:n,:user) on conflict do nothing",
        i=i,
        e=u["email"],
        n=b.note,
        user=u["id"],
    )
    await audit(c, u, "acknowledge", i, s)
    return await one(c, alarm_sql + " where a.id=:i", i=i)


def bounds(start, end, minutes=60):
    end = end or now()
    start = start or end - timedelta(minutes=minutes)
    a, b = [x if x.tzinfo else x.replace(tzinfo=UTC) for x in [start, end]]
    if a >= b:
        fail(422, "Start must be before end")
    return a, b


@router.get("/tags/{i}/history")
async def history(
    i: str,
    minutes: int = Query(30, ge=1, le=5256000),
    start: datetime | None = None,
    end: datetime | None = None,
    points: int | None = Query(None, ge=2, le=5000),
    u=Depends(auth),
    c=Depends(db),
):
    require(u, "trends.view")
    if not points:
        require(u, "trends.export")
    s = await owned(c, u, "tags", i)
    if not points:
        await audit(c, u, "export trend", i, s)
    tag = (await configs(c, "tags", s, u, i))[0]
    if "tags.view" not in u["permissions"]:
        tag = {
            k: tag[k]
            for k in ("id", "name", "unit", "precision", "equipment")
            if k in tag
        }
    a, b = bounds(start, end, minutes)
    p = dict(s=s, i=i, a=a, b=b)
    where = " from readings where site_id=:s and tag_id=:i and ts between :a and :b"
    stats = await one(
        c,
        "select count(value) count,min(value) min,max(value) max,avg(value) avg,count(*) total"
        + where,
        **p,
    )
    if points and stats["total"] > points:
        # Retain actual extremum timestamps and a quality marker per bucket.
        q = (
            """with buckets as (select ts,value,quality,status,
  floor(extract(epoch from (ts-cast(:a as timestamptz)))::double precision/:width) bin"""
            + where
            + """),
  extrema as (select bin,min(value) lo,max(value) hi from buckets group by bin)
  select min(ts) ts,value,min(status) status,quality from buckets join extrema using(bin) where value=lo or value=hi or quality!='good' group by bin,value,quality order by ts"""
        )
        p["width"] = (b - a).total_seconds() / points
    else:
        q = "select ts,value,status,quality" + where + " order by ts"
    return dict(tag=tag, stats=stats, readings=await rows(c, q, **p))


@router.get("/sparks")
async def sparks(site_id: str, ids: str, c=Depends(db), u=Depends(auth)):
    require(u, "dashboard.view", "trends.view", "designer.view", "mimics.view")
    scope(u, site_id)
    allowed = await signal_scope(c, u, site_id)
    return await rows(
        c,
        """select id,array(select value from readings r where r.tag_id=t.id and r.site_id=t.site_id order by ts desc limit 50) points from tags t where site_id=:s and id=any(:ids)""",
        s=site_id,
        ids=ids.split(",") if allowed is None else list(set(ids.split(",")) & allowed),
    )


@router.get("/reports/all_tags")
@router.get("/reports")
async def report(
    site_id: str,
    start: datetime,
    end: datetime,
    kind: Literal[
        "matrix", "single", "hour", "day", "month", "alarms", "availability"
    ] = "matrix",
    tag_id: str = "",
    fmt: Literal["json", "csv", "xlsx", "pdf"] = "json",
    preview: bool = False,
    u=Depends(auth),
    c=Depends(db),
):
    require(u, "reports.view")
    if fmt != "json" or not preview:
        require(u, "reports.export")
    if kind == "alarms":
        require(u, "alarms.view")
    scope(u, site_id)
    a, b = bounds(start, end)
    tz = await scalar(c, "select timezone from sites where id=:s", s=site_id)
    if not tz:
        fail(404, "Factory not found")
    p = dict(s=site_id, a=a, b=b, tz=tz)
    stats = None
    tags = []
    legacy = None
    where = " where r.site_id=:s and r.ts between :a and :b"
    if fmt == "csv" and kind in ("matrix", "single"):
        from app.reports.stream import csv_download

        catalogue = await rows(
            c,
            "select id,name,config->>'unit' unit from tags where site_id=:s order by name,id",
            s=site_id,
        )
        tag = (
            next((t for t in catalogue if t["id"] == tag_id), None)
            if kind == "single"
            else None
        )
        if kind == "single" and not tag:
            fail(404, "Tag not found")
        brand = await scalar(
            c,
            "select o.profile from customers o join sites s on s.customer_id=o.id where s.id=:id",
            id=site_id,
        )
        await audit(c, u, "export report", kind + " csv", site_id)
        return await csv_download(c, p, catalogue, tz, brand, tag)
    if fmt == "json" and not preview:
        await audit(c, u, "export report", kind + " json", site_id)
    if kind == "alarms":
        data = await rows(
            c,
            alarm_sql + " where a.site_id=:s and ts between :a and :b order by ts",
            **p,
        )
        keys = [
            "ts",
            "equipment",
            "tag_name",
            "severity",
            "value",
            "unit",
            "escalated_at",
            "escalated_value",
            "acknowledged",
            "ack_by",
            "ack_at",
            "ack_note",
            "cleared_at",
            "duration",
        ]
        header = keys
        values = [[r[k] for k in keys] for r in data]
    elif kind == "availability":
        # Time coverage of any valid signal from each device. Long gaps expire after the quality timeout.
        data = await rows(
            c,
            """with spans as (
  select d.id,d.name,t.id tid,r.quality,greatest(:a,r.ts) lo,
  least(:b,lead(r.ts) over(partition by t.id order by r.ts),r.ts+greatest((select coalesce((policy->>'freshness_seconds')::int,6) from system_settings),(d.config->>'poll_interval_ms')::float8*.004)*interval '1 second') hi
  from readings r join tags t on r.tag_id=t.id join devices d on d.id=t.device_id where r.site_id=:s and r.ts between cast(:a as timestamptz)-interval '4 days' and :b),
  ranges as (select id,unnest(range_agg(tstzrange(lo,hi))) period from spans where hi>lo and quality='good' group by id)
  select d.name,coalesce(sum(extract(epoch from upper(period)-lower(period))),0)::float8 seconds from devices d left join ranges r on r.id=d.id where d.site_id=:s group by d.id order by d.name""",
            **p,
        )
        header = ["Equipment", "Valid seconds", "Availability %"]
        values = [
            [
                r["name"],
                round(r["seconds"], 2),
                round(r["seconds"] / (b - a).total_seconds() * 100, 3),
            ]
            for r in data
        ]
    elif kind in ("hour", "day", "month"):
        data = await rows(
            c,
            """select date_trunc(:kind,r.ts,:tz) period,t.name,t.config->>'unit' unit,count(value) samples,min(value) low,max(value) high,avg(value) mean from readings r join tags t on t.id=r.tag_id"""
            + where
            + " group by period,t.id order by period,t.name",
            kind=kind,
            **p,
        )
        header = ["Period", "Tag", "Unit", "Samples", "Minimum", "Maximum", "Average"]
        values = [list(r.values()) for r in data]
    elif kind == "single":
        tag = await one(
            c,
            "select name,config->>'unit' unit from tags where id=:i and site_id=:s",
            i=tag_id,
            s=site_id,
        )
        if not tag:
            fail(404, "Tag not found")
        query = " from readings r" + where + " and tag_id=:i"
        stats = await one(
            c,
            "select count(*) total,count(value) count,min(value) min,max(value) max,avg(value) avg"
            + query,
            i=tag_id,
            **p,
        )
        data = await rows(
            c,
            "select ts,value,status,quality"
            + query
            + " order by ts"
            + (" limit 100" if preview and fmt == "json" else ""),
            i=tag_id,
            **p,
        )
        header = ["Timestamp", tag["name"], "Status", "Quality", "Unit"]
        values = [[*r.values(), tag["unit"]] for r in data]
    else:
        tags = await rows(
            c,
            "select id,name,config->>'unit' unit from tags where site_id=:s order by name,id",
            s=site_id,
        )
        header = ["Timestamp"] + [f"{t['name']} ({t['unit']})" for t in tags]
        if preview and fmt == "json":
            # Allocate at most a preview grid for large histories. Preserve same-time duplicates.
            group_count = (
                "select ts,max(n) multiplicity from (select ts,tag_id,count(*) n from readings r"
                + where
                + " group by ts,tag_id) records group by ts"
            )
            matrix_count = int(
                await scalar(
                    c,
                    "select coalesce(sum(multiplicity),0) from ("
                    + group_count
                    + ") grouped",
                    **p,
                )
            )
            where += (
                " and r.ts in (select ts from ("
                + group_count
                + ") grouped order by ts limit 100)"
            )
        data = await rows(
            c,
            "select ts,tag_id,value from readings r"
            + where
            + " order by ts,sample_id,tag_id",
            **p,
        )
        legacy = []
        seen = {}
        previous = None
        for r in data:
            if r["ts"] != previous:
                seen = {}
                previous = r["ts"]
                base = len(legacy)
            key = r["tag_id"]
            n = seen.get(key, 0)
            seen[key] = n + 1
            if base + n >= len(legacy):
                legacy.append(dict(ts=r["ts"]))
            legacy[base + n][key] = r["value"]
        values = (
            [[r["ts"]] + [r.get(t["id"]) for t in tags] for r in legacy]
            if fmt != "json" or preview
            else []
        )
    if fmt != "json":
        brand = await scalar(
            c,
            "select o.profile from customers o join sites s on s.customer_id=o.id where s.id=:id",
            id=site_id,
        )
        await audit(c, u, "export report", kind + " " + fmt, site_id)
        return await asyncio.to_thread(export, fmt, header, values, tz, brand)
    if legacy is not None and not preview:
        return dict(rows=legacy, count=len(legacy), tags=tags)
    total = len(values)
    if kind == "single":
        total = stats["total"]
    if kind == "matrix" and preview:
        total = matrix_count
    return dict(
        headers=header,
        rows=values[:100] if preview else values,
        count=total,
        stats=stats,
    )
