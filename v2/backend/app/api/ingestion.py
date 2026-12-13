import json
from datetime import timedelta
from time import perf_counter
from urllib.parse import parse_qsl
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from app.core.access import require
from app.core.policy import demo, policy, production
from app.core.security import (
    audit,
    auth,
    digest,
    fail,
    scope,
    secret,
)
from app.database.db import db, now, one, rows, run, uid
from app.repositories.config import configs
from app.schemas.inputs import Settings
from app.services.readings import record, sample
from app.services.timestamps import parse

router = APIRouter()
DEV = ["DeviceID", "deviceId", "device_id", "DeviceId"]
WHEN = ["timestamp", "DT", "Date", "ts"]
KEY = ["api_key", "ApiKey", "apiKey"]


def field(row, keys):
    return next((row[k] for k in keys if k in row and row[k] not in ("", None)), None)


@router.post("/log")
@router.post("/ingest")
@router.post("/ingest/{key}")
async def ingest(
    request: Request, key: str | None = None, api_key: str | None = None, c=Depends(db)
):
    started = perf_counter()
    if production() and (key or api_key):
        fail(400, "Use a header or payload credential")
    raw = (await request.body()).decode("utf-8-sig", errors="replace").strip()
    try:
        payload = json.loads(raw, parse_constant=lambda x: None)
    except ValueError:
        payload = (
            dict(parse_qsl(raw))
            if "=" in raw and not raw.startswith(("{", "["))
            else None
        )
    token = (
        request.headers.get("X-API-Key")
        or key
        or api_key
        or (field(payload, KEY) if isinstance(payload, dict) else None)
    )
    if not isinstance(token, str) or not token:
        fail(401, "Gateway key required")
    gateway = await one(
        c,
        "select g.site_id,s.timezone from gateways g join sites s on g.site_id=s.id join customers org on org.id=s.customer_id where org.active and digest=:d",
        d=digest(token),
    )
    if not gateway:
        fail(401, "Invalid gateway key")

    s = gateway["site_id"]
    zone = ZoneInfo(gateway["timezone"])

    async def log(
        code, note, n=0, errs=1, duplicates=0, mapping=0, late=0, newest=None
    ):
        metrics = dict(
            i=uid(),
            s=s,
            code=code,
            note=note,
            n=n,
            errs=errs,
            dup=duplicates,
            mapping=mapping,
            ms=round((perf_counter() - started) * 1000, 2),
            late=late,
            sample=newest,
        )
        await run(
            c,
            """insert into ingest_log(id,site_id,status,note,accepted,errors,duplicates,mapping_errors,latency_ms,late) values(:i,:s,:code,:note,:n,:errs,:dup,:mapping,:ms,:late)""",
            **metrics,
        )
        await run(
            c,
            """insert into gateway_totals as g(site_id,requests,accepted,rejected,duplicates,mapping_errors,late,received,latest_sample)
        values(:s,1,:n,:errs,:dup,:mapping,:late,case when cast(:n as bigint)>0 then now() end,:sample)
        on conflict(site_id) do update set requests=g.requests+1,accepted=g.accepted+excluded.accepted,
        rejected=g.rejected+excluded.rejected,duplicates=g.duplicates+excluded.duplicates,
        mapping_errors=g.mapping_errors+excluded.mapping_errors,late=g.late+excluded.late,
        received=greatest(g.received,excluded.received),latest_sample=greatest(g.latest_sample,excluded.latest_sample)""",
            **metrics,
        )

    if isinstance(payload, list):
        payload = {"readings": payload}
    if not isinstance(payload, dict):
        await log(400, "Invalid JSON or form")
        return JSONResponse({"detail": "Invalid JSON or form"}, 400)
    recs = payload.get("readings", payload)
    if not isinstance(recs, list):
        recs = [recs]
    if not recs or len(recs) > 5000:
        await log(422, "Empty or oversized batch")
        return JSONResponse({"detail": "Use 1 to 5000 records"}, 422)
    tags = await configs(c, "tags", s)
    mapped = {
        (t["external_id"], t["param_name"]): t
        for t in tags
        if t["param_name"] and t["external_id"]
    }
    devices = {d["external_id"] for d in await configs(c, "devices", s)}
    items = []
    errors = []
    warnings = []
    for idx, row in enumerate(recs):
        ext = (
            str(field(row, DEV))
            if isinstance(row, dict) and field(row, DEV) is not None
            else ""
        )
        ext = ext.strip()
        if not ext or ext not in devices:
            errors.append(
                dict(
                    index=idx,
                    error="device not registered" if ext else "missing DeviceID",
                )
            )
            continue
        raw_time = field(row, WHEN)
        try:
            ts = parse(raw_time, zone) if raw_time is not None else now()
        except (ValueError, OverflowError, OSError):
            ts = now()
            warnings.append(f"Record {idx} used receipt time")
        if ts > now() + timedelta(minutes=5):
            errors.append(dict(index=idx, error="future timestamp"))
            continue
        for param, v in row.items():
            if param in DEV + WHEN + KEY:
                continue
            t = mapped.get((ext.strip(), param))
            if not t:
                errors.append(dict(DeviceID=ext, param=param, error="no tag mapped"))
                continue
            try:
                items.append(sample(t, v, ts, "gateway"))
            except (TypeError, ValueError, OverflowError):
                errors.append(dict(param=param, error="non-numeric"))
    accepted = await record(c, s, items, {t["id"]: t for t in tags})
    duplicates = len(items) - len(accepted)
    mapping = sum(
        x["error"] in {"missing DeviceID", "device not registered", "no tag mapped"}
        for x in errors
    )
    latest = {t["id"]: t["last_update"] for t in tags}
    late = sum(
        bool(latest[x["tag_id"]] and latest[x["tag_id"]] > x["ts"]) for x in accepted
    )
    notes = [
        f"{n} {title}"
        for n, title in [
            (mapping, "mapping errors"),
            (len(errors) - mapping, "invalid"),
            (len(warnings), "used receipt time"),
            (late, "late"),
            (duplicates, "duplicates"),
        ]
        if n
    ]
    await log(
        200,
        ", ".join(notes) or "OK",
        len(accepted),
        len(errors),
        duplicates,
        mapping,
        late,
        max((x["ts"] for x in accepted), default=None),
    )
    return dict(
        accepted=len(accepted),
        results=accepted,
        errors=errors,
        warnings=warnings,
        duplicates=duplicates,
    )


@router.post("/ingest/keys/rotate")
async def rotate(site_id: str, c=Depends(db), u=Depends(auth)):
    require(u, "ingestion.manage")
    scope(u, site_id)
    token = secret()
    await run(
        c,
        "insert into gateways(site_id,digest) values(:s,:d) on conflict(site_id) do update set digest=:d,rotated_at=now()",
        s=site_id,
        d=digest(token),
    )
    await audit(c, u, "rotate gateway key", site_id, site_id)
    return {"key": token}


@router.get("/ingest/info")
async def info(site_id: str, c=Depends(db), u=Depends(auth)):
    require(u, "ingestion.view")
    scope(u, site_id)
    return dict(
        endpoint="/api/log",
        method="POST",
        auth_required=True,
        example_payload={"DeviceID": "1", "P1": "1305", "P2": "2004", "P3": "1840"},
        devices=[
            {k: d.get(k) for k in ("name", "external_id", "id")}
            for d in await configs(c, "devices", site_id, u)
        ],
    )


@router.get("/ingest/log")
async def logs(site_id: str, limit: int = 50, c=Depends(db), u=Depends(auth)):
    require(u, "ingestion.view")
    scope(u, site_id)
    return await rows(
        c,
        "select id,ts,status,accepted,errors,case when latency_ms is null then 'Legacy event' else note end note,latency_ms,duplicates,mapping_errors,late from ingest_log where site_id=:s order by ts desc limit :n",
        s=site_id,
        n=min(500, max(1, limit)),
    )


@router.get("/settings")
async def settings(site_id: str, c=Depends(db), u=Depends(auth)):
    require(u, "ingestion.view")
    scope(u, site_id)
    return await one(
        c,
        "select cast(:allowed as boolean) as simulation_allowed,*,exists(select 1 from gateways where site_id=:s) ingest_api_key_set from settings where site_id=:s",
        allowed=demo(),
        s=site_id,
    )


@router.put("/settings")
async def change(site_id: str, b: Settings, c=Depends(db), u=Depends(auth)):
    require(u, "ingestion.configure")
    scope(u, site_id)
    if not demo():
        fail(403, "Simulation unavailable in this deployment")
    prior = await one(c, "select * from settings where site_id=:s", s=site_id)
    await audit(
        c, u, "simulation", site_id, site_id, before=prior, after=b.model_dump()
    )
    return await one(
        c,
        "update settings set simulator_enabled=:simulator_enabled,scenario=:scenario where site_id=:s returning *",
        s=site_id,
        **b.model_dump(),
    )


@router.get("/ingest/monitor")
async def monitor(site_id: str, c=Depends(db), u=Depends(auth)):
    require(u, "ingestion.view")
    scope(u, site_id)
    p = await policy(c)
    row = await one(
        c,
        """select s.id,s.name factory,o.name customer,s.gateway_name,s.timezone,g.received,g.latest_sample,
        coalesce(g.received>=now()-:comm*interval '1 second',false) communicating,
        coalesce(g.latest_sample between now()-:fresh*interval '1 second' and now()+interval '5 minutes',false) fresh,
        coalesce(g.requests,0) requests,coalesce(g.accepted,0) accepted,coalesce(g.rejected,0) rejected,coalesce(g.duplicates,0) duplicates,
        coalesce(g.mapping_errors,0) mapping_errors,coalesce(g.late,0) late,
        (select count(*) from ingest_log where site_id=s.id and ts>now()-interval '60 seconds') frequency,
        (select percentile_cont(0.95) within group(order by latency_ms) from ingest_log where site_id=s.id and ts>now()-interval '1 hour') latency
        from sites s join customers o on s.customer_id=o.id left join gateway_totals g on g.site_id=s.id where s.id=:s""",
        s=site_id,
        comm=p.communication_seconds,
        fresh=p.freshness_seconds,
    )
    if not row:
        fail(404, "Unknown factory")
    return row
