import asyncio
import hashlib
import os
import secrets

import bcrypt
from fastapi import Depends, HTTPException, Request

from app.database.db import db, one, run, scalar


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def secret():
    return secrets.token_urlsafe(32)


def fail(code, msg):
    raise HTTPException(code, msg)


def root(u):
    return u["role"] in ("admin", "super_admin")


def admin(u):
    if not root(u):
        fail(403, "Super admin required")


def engineering(u):
    if u["role"] == "client":
        fail(403, "Engineering permission required")


def scope(u, s):
    if not s or not (root(u) or s in u["site_ids"]):
        fail(403, "Factory access denied")


def origin(req):
    src = req.headers.get("origin")
    return (
        not src
        or src in os.getenv("ALLOWED_ORIGINS", "").split(",")
        or src in ["http://" + req.headers["host"], "https://" + req.headers["host"]]
    )


def token(req):
    return req.cookies.get("access_token") or req.headers.get(
        "authorization", ""
    ).removeprefix("Bearer ")


user_query = """select id,email,name,role,can_ack,created_at,array(select site_id from user_sites where user_id=u.id) site_ids from users u"""


async def lookup(c, key):
    return await one(
        c,
        user_query
        + " where id=(select user_id from sessions where digest=:d and expires>now())",
        d=digest(key),
    )


async def auth(request: Request, c=Depends(db)):
    u = await lookup(c, token(request))
    if not u:
        fail(401, "Sign in required")
    return u


async def password(p):
    if not 10 <= len(p.encode()) <= 72:
        fail(422, "Password must contain 10–72 bytes")
    return (
        await asyncio.to_thread(bcrypt.hashpw, p.encode(), bcrypt.gensalt())
    ).decode()


async def audit(c, u, a, r, s=None):
    await run(
        c,
        "insert into audit_log(site_id,actor,action,resource) values (:s,:actor,:a,:r)",
        s=s,
        actor=u["email"],
        a=a,
        r=r,
    )


async def owned(c, u, t, i):
    assert t in ("devices", "tags", "alarms", "assets", "mimics", "sites")
    s = await scalar(
        c, f"select {'id' if t == 'sites' else 'site_id'} from {t} where id=:i", i=i
    )
    if not s:
        fail(404, "Record not found")
    scope(u, s)
    return s
