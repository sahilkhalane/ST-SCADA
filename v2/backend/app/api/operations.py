import asyncio
import os
import time
from datetime import UTC, datetime
from typing import Literal

import bcrypt
from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field

from app.core.access import require, root
from app.core.factors import generate, match
from app.core.policy import Policy, policy
from app.core.security import admin, audit, auth, digest, fail, scope, token
from app.database.db import db, js, one, rows, run, scalar
from app.reports.export import export

router = APIRouter()
STARTED = time.monotonic()


@router.get("/system")
async def system(c=Depends(db), u=Depends(auth)):
    admin(u)
    return (await policy(c)).model_dump()


@router.get("/defaults")
async def defaults(c=Depends(db), u=Depends(auth)):
    p = await policy(c)
    return {
        "application": p.application,
        "timezone": p.timezone,
        "default_role": p.default_role,
    }


@router.put("/system")
async def change(
    body: Policy | None = None,
    hours: int | None = Query(None, ge=1, le=24),
    c=Depends(db),
    u=Depends(auth),
):
    admin(u)
    await run(c, "select id from system_settings for update")
    old = (await policy(c)).model_dump()
    if body is None and hours is None:
        fail(422, "Settings required")
    new = {**old, **(body.model_dump(exclude_unset=True) if body else {})}
    if hours:
        new["session_hours"] = hours
    await run(
        c,
        "update system_settings set session_hours=:h,policy=:p",
        h=new["session_hours"],
        p=js(new),
    )
    if new["session_hours"] < old["session_hours"]:
        await run(
            c,
            "update sessions set expires=least(expires,created_at+:h*interval '1 hour')",
            h=new["session_hours"],
        )
    await audit(c, u, "update settings", "system", before=old, after=new)
    return new


@router.get("/system/info")
async def info(c=Depends(db), u=Depends(auth)):
    admin(u)
    from app.database.db import engine
    from app.websocket.feed import feeds

    return dict(
        version="2.0",
        build=os.getenv("BUILD_VERSION", "local"),
        environment=os.getenv("APP_ENV", "development"),
        backend="Online",
        uptime=int(time.monotonic() - STARTED),
        database="Online",
        sockets=sum(f.users for f in feeds.values()),
        pool=engine.pool.checkedout(),
        mfa_available=bool(os.getenv("MFA_KEY")),
        **await one(
            c,
            """select last_backup,pg_database_size(current_database()) as storage,
      exists(select 1 from pg_locks where locktype='advisory' and objid=479205 and database=(select oid from pg_database where datname=current_database()) and granted) worker from system_settings""",
        ),
    )


class Factor(BaseModel):
    current: str = Field(max_length=256)
    code: str = Field("", max_length=6)


@router.get("/me/mfa")
async def state(c=Depends(db), u=Depends(auth)):
    return {
        "available": bool(os.getenv("MFA_KEY")),
        "enabled": await scalar(
            c, "select mfa_cipher is not null from users where id=:i", i=u["id"]
        ),
    }


@router.post("/me/mfa/{step}")
async def factor(
    step: Literal["start", "confirm", "disable"],
    b: Factor,
    req: Request,
    c=Depends(db),
    u=Depends(auth),
):
    i = u["id"]
    r = await one(
        c,
        "select password_hash,mfa_cipher,last_factor,case when mfa_pending_until>now() then mfa_pending end pending from users where id=:i for update",
        i=i,
    )
    if len(b.current.encode()) > 72 or not await asyncio.to_thread(
        bcrypt.checkpw, b.current.encode(), r["password_hash"].encode()
    ):
        fail(403, "Current password is incorrect")
    if bool(r["mfa_cipher"]) != (step == "disable"):
        fail(409, "Refresh authenticator settings")
    if step == "start":
        seed, enc = generate()
        await run(
            c,
            "update users set mfa_pending=:enc,mfa_pending_until=now()+interval '10 minutes' where id=:i",
            enc=enc,
            i=i,
        )
        return {"seed": seed}
    cipher = r["pending"] if step == "confirm" else r["mfa_cipher"]
    count = match(cipher, b.code, r["last_factor"]) if cipher else None
    if count is None:
        fail(403, "Enter a fresh authenticator code or restart enrollment")
    await run(
        c,
        "update users set mfa_cipher=:enc,mfa_pending=null,mfa_pending_until=null,last_factor=:t where id=:i",
        i=i,
        enc=cipher if step == "confirm" else None,
        t=count if step == "confirm" else None,
    )
    await run(
        c,
        "delete from sessions where user_id=:i and digest<>:d",
        i=i,
        d=digest(token(req)),
    )
    await audit(c, u, "enable MFA" if step == "confirm" else "disable MFA", i)
    return {"ok": True}


@router.get("/audit")
async def logs(
    offset: int = Query(0, ge=0),
    site_id: str = "",
    customer_id: str = "",
    q: str = Query("", max_length=120),
    result: Literal["", "success", "failed"] = "",
    start: datetime | None = None,
    end: datetime | None = None,
    download: bool = False,
    c=Depends(db),
    u=Depends(auth),
):
    require(u, "audit.view")
    if download:
        require(u, "audit.export")
    if site_id:
        scope(u, site_id)
    if customer_id and not root(u) and customer_id != u["customer_id"]:
        fail(403, "Customer access denied")
    filters = ["(a.site_id=any(:ids) or :all)"]
    params = dict(
        ids=u["site_ids"],
        all=root(u),
        n=10000 if download else 100,
        o=0 if download else offset,
    )
    for key, val, clause in [
        ("site", site_id, "a.site_id=:site"),
        ("org", customer_id, "a.customer_id=:org"),
        (
            "term",
            q,
            "position(lower(:term) in lower(concat_ws(' ',a.actor,a.action,a.resource,s.name,o.name)))>0",
        ),
        ("result", result, "a.result=:result"),
        ("start", start, "ts>=:start"),
        ("end", end, "ts<:end"),
    ]:
        if val:
            params[key] = (
                val.replace(tzinfo=UTC)
                if isinstance(val, datetime) and not val.tzinfo
                else val
            )
            filters.append(clause)
    data = await rows(
        c,
        """select a.id,a.ts,a.actor,o.name customer,s.name factory,a.site_id,a.action,a.resource,a.result,a.changes
        from audit_log a left join sites s on s.id=a.site_id left join customers o on o.id=a.customer_id where """
        + " and ".join(filters)
        + " order by a.id desc limit :n offset :o",
        **params,
    )
    if not download:
        return data
    await audit(c, u, "export audit", str(len(data)), site_id or None)
    keys = [
        "ts",
        "actor",
        "customer",
        "factory",
        "action",
        "resource",
        "result",
        "changes",
    ]
    return await asyncio.to_thread(
        export,
        "csv",
        keys,
        [[js(row[k]) if k == "changes" else row[k] for k in keys] for row in data],
        "UTC",
    )
