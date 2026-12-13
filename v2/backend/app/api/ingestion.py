import json
from datetime import timedelta
from urllib.parse import parse_qsl

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from app.core.access import require
from app.core.security import (
    audit,
    auth,
    digest,
    fail,
    scope,
    secret,
)
from app.database.db import db, js, now, one, rows, run, scalar, uid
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


def clean(obj):
    if isinstance(obj, list):
        return [clean(x) for x in obj]
    if isinstance(obj, dict):
        return {
            k: clean(v)
            for k, v in obj.items()
            if k.lower()
            not in ("api_key", "apikey", "authorization", "password", "key", "token")
        }
    return obj


@router.post("/log")
@router.post("/ingest")
@router.post("/ingest/{key}")
async def ingest(
    request: Request, key: str | None = None, api_key: str | None = None, c=Depends(db)
):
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
    s = await scalar(
        c,
        "select g.site_id from gateways g join sites s on g.site_id=s.id join customers org on org.id=s.customer_id where org.active and digest=:d",
        d=digest(token),
    )
    if not s:
        fail(401, "Invalid gateway key")

    async def log(code, note, n=0, errs=1):
        await run(
            c,
            "insert into ingest_log(id,site_id,status,note,accepted,errors,raw_body,ip,content_type) values(:i,:s,:code,:note,:n,:errs,:raw,:ip,:ct)",
            i=uid(),
            s=s,
            code=code,
            note=note,
            n=n,
            errs=errs,
            raw=js(clean(payload))[:2000] if payload else "[invalid payload]",
            ip=request.client.host if request.client else "",
            ct=request.headers.get("content-type", ""),
        )

    if not isinstance(payload, dict):
        await log(400, "Invalid JSON or form")
        return JSONResponse({"detail": "Invalid JSON or form"}, 400)
    recs = payload.get("readings", payload)
    if not isinstance(recs, list):
        recs = [recs]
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
            ts = parse(raw_time) if raw_time is not None else now()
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
    await log(
        200,
        (js(errors[:3] + warnings[:2]) if errors or warnings else "ok")
        + (f" ({duplicates} duplicates)" if duplicates else ""),
        len(accepted),
        len(errors),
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
        "select * from ingest_log where site_id=:s order by ts desc limit :n",
        s=site_id,
        n=min(500, max(1, limit)),
    )


@router.get("/settings")
async def settings(site_id: str, c=Depends(db), u=Depends(auth)):
    require(u, "ingestion.view")
    scope(u, site_id)
    return await one(
        c,
        "select *,exists(select 1 from gateways where site_id=:s) ingest_api_key_set from settings where site_id=:s",
        s=site_id,
    )


@router.put("/settings")
async def change(site_id: str, b: Settings, c=Depends(db), u=Depends(auth)):
    require(u, "ingestion.configure")
    scope(u, site_id)
    await audit(c, u, "simulation", js(b.model_dump()), site_id)
    return await one(
        c,
        "update settings set simulator_enabled=:simulator_enabled,scenario=:scenario where site_id=:s returning *",
        s=site_id,
        **b.model_dump(),
    )
