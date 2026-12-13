import csv
import io
from datetime import datetime

from fastapi import APIRouter, Body, Depends, Response
from pydantic import ValidationError

from app.core.security import admin, audit, auth, engineering, fail, owned, root, scope
from app.database.db import db, one, rows, run, scalar, uid
from app.repositories.config import configs, site, store
from app.schemas.inputs import Customer, Device, Site, Tag

router = APIRouter()


@router.get("/customers")
async def customers(c=Depends(db), u=Depends(auth)):
    admin(u)
    return await rows(c, "select * from customers order by name")


@router.post("/customers")
@router.put("/customers/{i}")
async def customer(b: Customer, i: str | None = None, c=Depends(db), u=Depends(auth)):
    admin(u)
    await audit(c, u, "save customer", b.name)
    return await one(
        c,
        "update customers set name=:n where id=:i returning *"
        if i
        else "insert into customers values(:i,:n) returning *",
        n=b.name,
        i=i or uid(),
    )


@router.get("/sites")
async def sites(c=Depends(db), u=Depends(auth)):
    return await rows(
        c,
        """select s.id,s.name,s.location,s.description,s.timezone,s.branding,s.customer_id,c.name customer,t.simulator_enabled,t.scenario
 from sites s join customers c on c.id=s.customer_id join settings t on t.site_id=s.id where :all or s.id=any(:ids) order by s.created_at,s.name""",
        all=root(u),
        ids=u["site_ids"],
    )


@router.post("/sites")
@router.put("/sites/{i}")
async def save_site(b: Site, i: str | None = None, c=Depends(db), u=Depends(auth)):
    admin(u)
    if i:
        await owned(c, u, "sites", i)
    r = await site(c, b, i)
    await audit(c, u, "save site", r["id"], r["id"])
    return r


@router.get("/sites/{i}/stats")
async def stats(i: str, c=Depends(db), u=Depends(auth)):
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
    data = await configs(c, "devices", site_id, u)
    if u["role"] == "client":
        return [
            {k: r[k] for k in ("id", "site_id", "name", "device_type")} for r in data
        ]
    return data


@router.get("/tags")
async def tags(
    site_id: str | None = None,
    device_id: str | None = None,
    c=Depends(db),
    u=Depends(auth),
):
    return await configs(c, "tags", site_id, u, device=device_id)


@router.get("/tags.csv")
async def export(site_id: str, c=Depends(db), u=Depends(auth)):
    engineering(u)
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
    engineering(u)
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
    s = await owned(c, u, "tags", i)
    return (await configs(c, "tags", s, u, i))[0]


async def update(t, b, i, u, c):
    engineering(u)
    scope(u, b.site_id)
    if i and await owned(c, u, t, i) != b.site_id:
        fail(422, "Cannot transfer between factories")
    r = await store(c, b, i, not i)
    await audit(c, u, "save " + t, r["id"], b.site_id)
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
    if table == "sites":
        admin(u)
    engineering(u)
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
