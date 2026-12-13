import asyncio
import os

import bcrypt
from fastapi import APIRouter, Depends, Request, Response

from app.core.security import (
    admin,
    audit,
    auth,
    digest,
    fail,
    password,
    secret,
    token,
    user_query,
)
from app.database.db import db, one, rows, run, scalar, uid
from app.schemas.inputs import Login, User

router = APIRouter()


@router.post("/auth/login")
async def login(body: Login, response: Response, c=Depends(db)):
    r = await one(
        c, "select id,password_hash from users where email=:e", e=body.email.lower()
    )
    if not r or not await asyncio.to_thread(
        bcrypt.checkpw, body.password.encode(), r["password_hash"].encode()
    ):
        fail(401, "Invalid login")
    u = await one(c, user_query + " where id=:i", i=r["id"])
    key = secret()
    ttl = 3600 * await scalar(c, "select session_hours from system_settings")
    await run(c, "delete from sessions where expires<=now()")
    await run(
        c,
        "insert into sessions values(:d,:i,now()+:ttl * interval '1 second')",
        d=digest(key),
        i=r["id"],
        ttl=ttl,
    )
    response.set_cookie(
        "access_token",
        key,
        httponly=True,
        samesite="strict",
        secure=os.getenv("COOKIE_SECURE", "true") == "true",
        max_age=ttl,
    )
    await audit(c, u, "login", u["id"])
    return dict(token=key, user=u)


@router.get("/auth/me")
async def me(u=Depends(auth)):
    return u


@router.post("/auth/logout")
async def logout(request: Request, response: Response, c=Depends(db)):
    await run(c, "delete from sessions where digest=:d", d=digest(token(request)))
    response.delete_cookie("access_token")
    return {"ok": True}


@router.get("/users")
async def users(u=Depends(auth), c=Depends(db)):
    admin(u)
    return await rows(c, user_query + " order by name")


@router.post("/auth/register")
@router.put("/users/{user_id}")
async def save(body: User, user_id: str | None = None, u=Depends(auth), c=Depends(db)):
    admin(u)
    i = user_id or uid()
    if i == u["id"] and body.role not in ("super_admin", "admin"):
        fail(400, "Cannot demote yourself")
    p = dict(i=i, n=body.name, r=body.role, a=body.can_ack)
    if user_id:
        if not (
            await run(c, "update users set name=:n,role=:r,can_ack=:a where id=:i", **p)
        ).rowcount:
            fail(404, "User missing")
        if body.password:
            await run(
                c,
                "update users set password_hash=:h where id=:i",
                h=await password(body.password),
                i=i,
            )
        await run(c, "delete from sessions where user_id=:i", i=i)
    else:
        if not body.email:
            fail(422, "Email required")
        await run(
            c,
            "insert into users(id,email,name,password_hash,role,can_ack) values(:i,:e,:n,:h,:r,:a)",
            e=body.email.lower(),
            h=await password(body.password),
            **p,
        )
    await run(c, "delete from user_sites where user_id=:i", i=i)
    for s in set(body.site_ids):
        await run(c, "insert into user_sites values (:i,:s)", i=i, s=s)
    await audit(c, u, "save user", i)
    return await one(c, user_query + " where id=:i", i=i)


@router.delete("/users/{i}")
async def remove(i: str, u=Depends(auth), c=Depends(db)):
    admin(u)
    if i == u["id"]:
        fail(400, "Cannot delete yourself")
    await run(c, "delete from users where id=:i", i=i)
    await audit(c, u, "delete user", i)
    return {"ok": True}


@router.get("/audit")
async def logs(offset: int = 0, u=Depends(auth), c=Depends(db)):
    admin(u)
    return await rows(
        c,
        "select * from audit_log order by id desc limit 200 offset :n",
        n=max(0, offset),
    )


@router.get("/system")
async def system(u=Depends(auth), c=Depends(db)):
    admin(u)
    return await one(c, "select * from system_settings")


@router.put("/system")
async def change(hours: int, u=Depends(auth), c=Depends(db)):
    admin(u)
    if not 1 <= hours <= 24:
        fail(422, "Choose 1 to 24 hours")
    await audit(c, u, "session hours", str(hours))
    return await one(
        c, "update system_settings set session_hours=:n returning *", n=hours
    )
