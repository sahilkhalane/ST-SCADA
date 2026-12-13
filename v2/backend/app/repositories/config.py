from app.core.security import fail, root, scope
from app.database.db import js, one, rows, run, uid


async def site(c, b, i=None):
    customer = await one(
        c,
        "insert into customers(id,name) values(:id,:name) on conflict(name) do update set name=excluded.name returning id",
        id=uid(),
        name=b.customer.strip(),
    )
    p = dict(b.model_dump(), id=i or uid(), cid=customer["id"])
    await run(
        c,
        """insert into sites(id,name,customer_id,location,description,timezone,branding,code,logo,default_mimic,gateway_name) values(:id,:name,:cid,:location,:description,:timezone,:branding,:code,:logo,:default_mimic,:gateway_name)
 on conflict(id) do update set name=:name,customer_id=:cid,location=:location,description=:description,timezone=:timezone,branding=:branding,code=:code,logo=:logo,default_mimic=:default_mimic,gateway_name=:gateway_name""",
        **p,
    )
    await run(
        c, "insert into settings(site_id) values(:id) on conflict do nothing", **p
    )
    return p


async def store(c, b, i=None, create=True):
    t = "tags" if hasattr(b, "device_id") else "devices"
    s = b.site_id
    if t == "tags":
        if not await one(
            c, "select id from devices where site_id=:s and id=:i", s=s, i=b.device_id
        ):
            fail(422, "Choose a device at this factory")
        keys = ["device_id", "param_name"]
    else:
        keys = ["external_id"]
    names = ["site_id", "name", *keys, "config"]
    p = {x: getattr(b, x).strip() for x in names[:-1]}
    p.update(id=i or uid(), config=js(b.model_dump(exclude=set(names))))
    if create:
        q = f"insert into {t} (id,{','.join(names)}) values(:id,{','.join(':' + x for x in names)})"
    else:
        q = (
            f"update {t} set "
            + ",".join(
                x + "=:" + x
                if x != "config"
                else "config=config || cast(:config as jsonb)"
                for x in names[1:]
            )
            + " where id=:id and site_id=:site_id"
        )
    await run(c, q, **p)
    await run(c, "update sites set rev=rev+1 where id=:site_id", **p)
    return dict(b.model_dump(), id=p["id"])


async def configs(
    c, t, s=None, u=None, i=None, device=None, limit=None, offset=0, search=""
):
    assert t in ("devices", "tags")
    if u and s:
        scope(u, s)
    where = []
    p = {}
    if s:
        where.append("a.site_id=:s")
        p["s"] = s
    elif u and not root(u):
        where.append("a.site_id=any(:ids)")
        p["ids"] = u["site_ids"]
    if i:
        where.append("a.id=:i")
        p["i"] = i
    if device:
        where.append("a.device_id=:d")
        p["d"] = device
    q = (
        "select a.* from devices a"
        if t == "devices"
        else """select a.*,d.name equipment,d.external_id,l.value current_value,l.status current_status,l.ts last_update,l.quality,l.source from tags a join devices d on a.device_id=d.id left join latest l on a.id=l.tag_id"""
    )
    if search:
        where.append(
            "position(lower(:search) in lower(concat_ws(' ',a.name,a.id,a.param_name,a.config->>'unit',d.name)))>0"
        )
        p["search"] = search
    if limit:
        p.update(limit=limit, offset=offset)
    data = await rows(
        c,
        q
        + (" where " + " and ".join(where) if where else "")
        + " order by a.created_at,a.id"
        + (" limit :limit offset :offset" if limit else ""),
        **p,
    )
    return [{**x.pop("config"), **x} for x in data]
