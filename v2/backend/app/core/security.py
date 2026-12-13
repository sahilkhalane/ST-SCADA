import asyncio
import hashlib
import os
import secrets

import bcrypt
from fastapi import Depends, HTTPException, Request

from app.core.access import can, resolve
from app.core.access import root as root
from app.core.policy import Policy, policy, production
from app.database.db import db, js, one, rows, run, scalar


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def secret():
    return secrets.token_urlsafe(32)


def fail(code, msg):
    raise HTTPException(code, msg)


def admin(u):
    if not root(u):
        fail(403, "Super admin required")


def scope(u, s):
    if not s or not (root(u) or s in u["site_ids"]):
        fail(403, "Factory access denied")


def origin(req):
    src = req.headers.get("origin")
    if production():
        if src:
            return src in os.getenv("ALLOWED_ORIGINS", "").split(",")
        return req.scope["type"] == "http" and (
            "access_token" not in req.cookies
            and req.url.path != "/api/auth/login"
            or req.headers.get("x-scada-request") == "1"
        )
    return (
        not src
        or src in os.getenv("ALLOWED_ORIGINS", "").split(",")
        or src in ["http://" + req.headers["host"], "https://" + req.headers["host"]]
    )


def token(req):
    return req.cookies.get("access_token") or req.headers.get(
        "authorization", ""
    ).removeprefix("Bearer ")


ACCOUNT = """select u.id,u.email,u.name,u.role,u.can_ack,u.customer_id,u.all_sites,u.screen_ids,u.overrides,
r.permissions grants,r.label role_label,
case when u.status='suspended' and u.suspended_until<=now() then 'active' else u.status end status,
array(select s.id from sites s where (s.customer_id=u.customer_id or u.customer_id is null)
 and (u.all_sites and u.customer_id=s.customer_id or exists(select 1 from user_sites us where us.user_id=u.id and us.site_id=s.id)) order by s.name) site_ids"""
FROM = " from users u join roles r on r.name=u.role left join customers org on org.id=u.customer_id "
USER_QUERY = (
    ACCOUNT
    + """,u.profile,u.created_at,u.last_login,u.suspended_until,org.name customer,
(select count(*) from sessions se where se.user_id=u.id and se.expires>now()) active_sessions"""
    + FROM
)
ELIGIBLE = """ and (u.status='active' or (u.status='suspended' and u.suspended_until<=now())) and coalesce(org.active,true)"""


def identity(row):
    if row:
        row.update(row.pop("profile", {}))
        row["permissions"] = sorted(
            resolve(row["role"], row.pop("grants"), row["overrides"], row["can_ack"])
        )
        row["can_ack"] = "alarms.acknowledge" in row["permissions"]
    return row


async def lookup(c, key, full=False):
    extra = (
        ",u.preferences,u.profile,u.created_at,u.last_login,org.name customer"
        if full
        else ""
    )
    row = identity(
        await one(
            c,
            ACCOUNT
            + extra
            + FROM
            + " where u.id=(select user_id from sessions where digest=:d and expires>now())"
            + ELIGIBLE,
            d=digest(key),
        )
    )

    if row and full:
        prefs = row["preferences"]
        if not root(row) and prefs.get("factory") not in row["site_ids"]:
            prefs.pop("factory", None)
            prefs.pop("mimic", None)
        if not can(row, "mimics.view") or (
            row["screen_ids"] is not None
            and prefs.get("mimic") not in row["screen_ids"]
        ):
            prefs.pop("mimic", None)
        for site_id, config in list(prefs.get("dashboards", {}).items()):
            if not root(row) and site_id not in row["site_ids"]:
                prefs["dashboards"].pop(site_id)
            elif not can(row, "mimics.view") or (
                row["screen_ids"] is not None
                and config.get("screen") not in row["screen_ids"]
            ):
                config.pop("screen", None)
    return row


async def auth(request: Request, c=Depends(db)):
    u = await lookup(c, token(request), request.url.path == "/api/auth/me")
    if not u:
        fail(401, "Sign in required")
    return u


async def password(p, c=None):
    rule = await policy(c) if c is not None else Policy()
    if (
        len(p) < rule.password_length
        or len(p.encode()) > 72
        or len(set(p)) < 5
        or p.isdigit()
        or p.isalpha()
        and len(p) < 16
    ):
        fail(
            422,
            f"Use at least {rule.password_length} characters with varied letters, digits or symbols, up to 72 bytes",
        )
    if rule.mixed_case and not (
        any(x.islower() for x in p)
        and any(x.isupper() for x in p)
        and any(x.isdigit() for x in p)
    ):
        fail(422, "Include upper and lower case letters and a digit")
    return (
        await asyncio.to_thread(bcrypt.hashpw, p.encode(), bcrypt.gensalt())
    ).decode()


# Positive allowlist: never serialize a full request, user profile, connection string or credential.
AUDITED = set(Policy.model_fields) | set(
    "role site_ids customer_id all_sites can_ack screen_ids overrides status permissions active code external_id param_name device_id scale offset unit min_value max_value warning_high warning_low critical_high critical_low poll_interval_ms connector revision scenario simulator_enabled default_mimic gateway_name".split()
)


async def audit(
    c,
    u,
    a,
    r,
    s=None,
    subject=None,
    *,
    before=None,
    after=None,
    result="success",
    customer=None,
):
    before, after = before or {}, after or {}
    changes = {
        k: [before.get(k), after.get(k)]
        for k in AUDITED
        if before.get(k) != after.get(k)
    }
    await run(
        c,
        """insert into audit_log(site_id,actor,action,resource,actor_id,subject_id,customer_id,result,changes)
    values (:s,:actor,:a,:r,:aid,:subject,coalesce(:customer,(select customer_id from sites where id=:s),(select customer_id from users where id=coalesce(:subject,:aid))),:result,:changes)""",
        s=s,
        actor=u.get("email", "Unknown"),
        aid=u.get("id"),
        subject=subject,
        a=a,
        r=r,
        customer=customer,
        result=result,
        changes=js(changes),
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


async def signal_scope(c, u, site):
    """A screen-only principal sees just the bindings of its readable diagrams."""
    if not can(u, "designer.view", "mimics.view") or can(
        u,
        "dashboard.view",
        "tags.view",
        "devices.view",
        "trends.view",
        "alarms.view",
        "designer.edit",
    ):
        return None
    data = await rows(
        c,
        """select distinct x.tag_id from mimics m
        cross join lateral jsonb_array_elements((case when :draft then m.draft else m.published end)->'widgets') w
        cross join lateral (values (w->>'tag_id'),(w->>'fault'),(w->>'visible')) x(tag_id)
        where m.site_id=:s and (:all or m.id=any(:ids)) and coalesce(x.tag_id,'')<>''""",
        s=site,
        draft=can(u, "designer.view"),
        all=u["screen_ids"] is None,
        ids=u["screen_ids"] or [],
    )
    return {r["tag_id"] for r in data}
