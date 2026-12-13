import csv
import io
from datetime import datetime

from fastapi import APIRouter, Body, Depends, Query, Response
from pydantic import ValidationError

from app.api.mimics import check_picture
from app.core.access import LIVE, can, require, screen
from app.core.policy import policy
from app.core.security import admin, audit, auth, fail, owned, root, scope, signal_scope
from app.database.db import db, js, one, rows, run, scalar, uid
from app.repositories.config import configs, site, store
from app.schemas.access import Organization
from app.schemas.inputs import Device, Site, Tag

router = APIRouter()


@router.get("/customers")
async def customers(site_id: str = "", c=Depends(db), u=Depends(auth)):
    require(u, "customers.view")
    if site_id:
        scope(u, site_id)
    data = await rows(
        c,
        """select o.*,array(select s.id from sites s where s.customer_id=o.id and (:all or s.id=any(:sites))) site_ids,
    (select count(*) from users a where a.customer_id=o.id and a.status<>'archived') users
    from customers o where :all or id=:cid order by name""",
        all=root(u),
        cid=u["customer_id"],
        sites=u["site_ids"],
    )
    for x in data:
        x.update(x.pop("profile"))
    return data


@router.post("/customers")
@router.put("/customers/{i}")
async def customer(
    b: Organization, i: str | None = None, c=Depends(db), u=Depends(auth)
):
    if i:
        require(u, "customers.edit")
        if not root(u) and (i != u["customer_id"] or not b.active):
            fail(403, "Customer administration denied")
    else:
        admin(u)
    check_picture(b.logo)
    key = i or uid()
    p = dict(
        i=key,
        n=b.name.strip(),
        code=b.code.strip(),
        active=b.active,
        profile=js(b.model_dump(exclude={"name", "code", "active"})),
    )
    r = await one(
        c,
        "update customers set name=:n,code=:code,active=:active,profile=:profile where id=:i returning id,name"
        if i
        else "insert into customers(id,name,code,active,profile) values(:i,:n,:code,:active,:profile) returning id,name",
        **p,
    )
    if not r:
        fail(404, "Customer missing")
    if not b.active:
        await run(
            c,
            "delete from sessions where user_id in (select id from users where customer_id=:i)",
            i=key,
        )
    await audit(c, u, "save customer", key, customer=key, after=b.model_dump())
    return r


@router.get("/sites")
async def sites(c=Depends(db), u=Depends(auth)):
    data = await rows(
        c,
        """select s.*,c.name customer,c.active,c.code customer_code,t.simulator_enabled,t.scenario,
    c.profile->>'logo' customer_logo,c.profile->>'dashboard_title' dashboard_title,c.profile->>'accent' accent,
    c.profile->>'report_header' report_header,c.profile->>'report_footer' report_footer,
    exists(select 1 from gateways g where g.site_id=s.id) gateway_linked,
    (select count(*) from devices d where d.site_id=s.id) devices_count,
    (select count(*) from users a where a.customer_id=c.id and a.status<>'archived' and (a.all_sites or exists(select 1 from user_sites us where us.user_id=a.id and us.site_id=s.id))) users_count,
    exists(select 1 from latest l join tags tg on tg.id=l.tag_id join devices d on d.id=tg.device_id where l.site_id=s.id and l.quality='good' and l.ts<=now()+interval '5 minutes' and now()-l.ts<=greatest((select coalesce((policy->>'freshness_seconds')::int,6) from system_settings),(d.config->>'poll_interval_ms')::float8*.004)*interval '1 second') connected
    from sites s join customers c on c.id=s.customer_id join settings t on t.site_id=s.id where :all or s.id=any(:ids) order by s.created_at,s.name""",
        all=root(u),
        ids=u["site_ids"],
    )
    for row in data:
        if not can(u, "sites.view"):
            for key in ("gateway_name", "gateway_linked", "users_count", "description"):
                row.pop(key, None)
        if not can(u, "mimics.view") or (
            u["screen_ids"] is not None and row["default_mimic"] not in u["screen_ids"]
        ):
            row["default_mimic"] = None
    return data


@router.post("/sites")
@router.put("/sites/{i}")
async def save_site(b: Site, i: str | None = None, c=Depends(db), u=Depends(auth)):
    require(u, "sites.edit" if i else "sites.create")
    check_picture(b.logo)
    if i:
        await owned(c, u, "sites", i)
    org = await scalar(
        c, "select id from customers where name=:n", n=b.customer.strip()
    )
    if not root(u) and (not org or org != u["customer_id"]):
        fail(403, "Only Super Admin can onboard customers")
    if i and org != await scalar(c, "select customer_id from sites where id=:i", i=i):
        fail(409, "Moving a populated factory between customers is restricted")
    if b.default_mimic:
        screen(u, b.default_mimic)
        if not i or not await scalar(
            c,
            "select 1 from mimics where id=:m and site_id=:s and published is not null",
            m=b.default_mimic,
            s=i,
        ):
            fail(422, "Invalid default screen")
    if not i and "timezone" not in b.model_fields_set:
        b.timezone = (await policy(c)).timezone
    r = await site(c, b, i)
    if not i and not root(u) and not u["all_sites"]:
        await run(c, "insert into user_sites values(:i,:s)", i=u["id"], s=r["id"])
    await audit(c, u, "save site", r["id"], r["id"])
    return r


@router.get("/monitor")
async def monitor(site_id: str, c=Depends(db), u=Depends(auth)):
    require(u, *LIVE, "reports.view", "ingestion.view")
    scope(u, site_id)
    devices = await configs(c, "devices", site_id, u)
    tags = await configs(c, "tags", site_id, u)
    permitted = await signal_scope(c, u, site_id)
    if permitted is not None:
        tags = [t for t in tags if t["id"] in permitted]
        assigned = {t["device_id"] for t in tags}
        devices = [d for d in devices if d["id"] in assigned]
    gateway = can(u, "ingestion.view")
    return dict(
        devices=[
            {
                k: d.get(k)
                for k in (
                    "id",
                    "name",
                    "site_id",
                    "device_type",
                    "area",
                    *(["external_id"] if gateway else []),
                )
            }
            for d in devices
        ],
        tags=[
            {
                k: t.get(k)
                for k in (
                    "id",
                    "name",
                    "site_id",
                    "device_id",
                    "equipment",
                    "unit",
                    "precision",
                    "min_value",
                    "max_value",
                    "tag_type",
                    *(["param_name"] if gateway else []),
                    "critical_high",
                    "critical_low",
                    "warning_high",
                    "warning_low",
                )
            }
            for t in tags
        ],
    )


@router.get("/sites/{i}/stats")
async def stats(i: str, c=Depends(db), u=Depends(auth)):
    require(u, "sites.view")
    scope(u, i)
    counts = {
        t: await scalar(c, f"select count(*) from {t} where site_id=:i", i=i)
        for t in ("readings", "tags", "devices", "alarms")
    }
    counts["active_alarms"] = await scalar(
        c, "select count(*) from alarms where site_id=:i and active", i=i
    )
    return counts


@router.post("/sites/{i}/purge")
async def purge(
    i: str,
    readings: bool = Body(True),
    alarms: bool = Body(True),
    active_too: bool = Body(False),
    ingest_log: bool = Body(False),
    before: datetime | None = Body(None),
    c=Depends(db),
    u=Depends(auth),
):
    admin(u)
    scope(u, i)
    deleted = {}
    for t, on in zip(
        ("readings", "alarms", "ingest_log"), (readings, alarms, ingest_log)
    ):
        if on:
            q = (
                f"delete from {t} where site_id=:i"
                + (" and ts<:b" if before else "")
                + (" and not active" if t == "alarms" and not active_too else "")
            )
            deleted[t] = (await run(c, q, i=i, b=before)).rowcount
    await audit(c, u, "purge", str(deleted), i)
    return dict(site_id=i, deleted=deleted)


@router.get("/devices")
async def devices(site_id: str | None = None, c=Depends(db), u=Depends(auth)):
    require(u, "devices.view")
    return await configs(c, "devices", site_id, u)


@router.get("/tags")
async def tags(
    site_id: str | None = None,
    device_id: str | None = None,
    limit: int | None = Query(None, ge=1, le=500),
    offset: int = Query(0, ge=0),
    search: str = Query("", max_length=160),
    c=Depends(db),
    u=Depends(auth),
):
    require(u, "tags.view")
    return await configs(
        c,
        "tags",
        site_id,
        u,
        device=device_id,
        limit=limit,
        offset=offset,
        search=search,
    )


@router.get("/tags.csv")
async def export(site_id: str, c=Depends(db), u=Depends(auth)):
    require(u, "tags.export")
    await audit(c, u, "export tags", "CSV", site_id)
    f = io.StringIO()
    w = csv.DictWriter(f, fieldnames=["id", *Tag.model_fields], extrasaction="ignore")
    w.writeheader()
    for r in await configs(c, "tags", site_id, u):
        w.writerow(
            {
                k: (
                    "'" + v
                    if isinstance(v, str) and v.startswith(("=", "+", "-", "@"))
                    else v
                )
                for k, v in r.items()
            }
        )
    return Response(
        f.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="tags.csv"'},
    )


@router.post("/tags/import")
async def bulk(
    site_id: str,
    data: str = Body(media_type="text/plain"),
    c=Depends(db),
    u=Depends(auth),
):
    require(u, "tags.import")
    scope(u, site_id)
    count = 0
    for n, r in enumerate(csv.DictReader(io.StringIO(data.lstrip("\ufeff"))), 2):
        if r.get("site_id", site_id) != site_id:
            fail(422, f"Wrong site on row {n}")
        try:
            b = Tag.model_validate(
                {**{k: v for k, v in r.items() if v != ""}, "site_id": site_id}
            )
        except ValidationError as ex:
            fail(422, f"Row {n} " + ex.errors()[0]["msg"])
        await store(c, b)
        count += 1
    if not count:
        fail(422, "No rows")
    await audit(c, u, "import tags", str(count), site_id)
    return dict(imported=count)


@router.get("/tags/{i}")
async def tag(i: str, c=Depends(db), u=Depends(auth)):
    require(u, "tags.view")
    s = await owned(c, u, "tags", i)
    return (await configs(c, "tags", s, u, i))[0]


async def update(t, b, i, u, c):
    require(u, t + (".edit" if i else ".create"))
    scope(u, b.site_id)
    if i and await owned(c, u, t, i) != b.site_id:
        fail(422, "Cannot transfer between factories")
    prior = (await configs(c, t, b.site_id, u, i))[0] if i else None
    r = await store(c, b, i, not i)
    await audit(c, u, "save " + t, r["id"], b.site_id, before=prior, after=r)
    return r


@router.post("/devices")
@router.put("/devices/{i}")
async def device(b: Device, i: str | None = None, c=Depends(db), u=Depends(auth)):
    return await update("devices", b, i, u, c)


@router.post("/tags")
@router.put("/tags/{i}")
async def save_tag(b: Tag, i: str | None = None, c=Depends(db), u=Depends(auth)):
    return await update("tags", b, i, u, c)


@router.delete("/{table}/{i}")
async def delete(table: str, i: str, c=Depends(db), u=Depends(auth)):
    if table not in ("sites", "devices", "tags", "mimics"):
        fail(404, "Unknown resource")
    require(u, ("designer" if table == "mimics" else table) + ".delete")
    if table == "mimics":
        screen(u, i)
    s = await owned(c, u, table, i)
    if table in ("devices", "tags"):
        await run(
            c,
            "update alarms set active=false,cleared_at=now() where active and site_id=:s and tag_id in (select id from tags where "
            + ("id" if table == "tags" else "device_id")
            + "=:i)",
            s=s,
            i=i,
        )
    await run(c, f"delete from {table} where id=:i", i=i)
    await run(c, "update sites set rev=rev+1 where id=:s", s=s)
    await audit(c, u, "delete " + table, i, s)
    return {"ok": True}
