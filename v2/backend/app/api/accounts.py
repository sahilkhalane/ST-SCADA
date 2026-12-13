import asyncio
import os

import bcrypt
from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import JSONResponse

from app.api.mimics import check_picture
from app.core.access import (
    ACTIONS,
    MODULES,
    ROOTS,
    require,
    resolve,
    root,
    screen,
    validate_permissions,
)
from app.core.factors import match
from app.core.policy import policy, production
from app.core.security import (
    ELIGIBLE,
    USER_QUERY,
    admin,
    audit,
    auth,
    digest,
    fail,
    identity,
    lookup,
    password,
    scope,
    secret,
    token,
)
from app.database.db import db, js, now, one, rows, run, scalar, uid
from app.schemas.access import Contact, Password, Preferences, Role, User
from app.schemas.inputs import Login

router = APIRouter()


@router.post("/auth/login")
async def login(body: Login, request: Request, response: Response, c=Depends(db)):
    rule = await policy(c)
    identity_hash = digest(body.email.lower())
    # Serialize concurrent attempts for one identity across API replicas.
    attempt = await one(
        c,
        """insert into login_attempts(identity_hash) values(:k)
        on conflict(identity_hash) do update set failures=case when login_attempts.started<now()-:mins*interval '1 minute' then 0 else login_attempts.failures end,
        started=case when login_attempts.started<now()-:mins*interval '1 minute' then now() else login_attempts.started end returning failures""",
        k=identity_hash,
        mins=rule.lock_minutes,
    )
    if attempt["failures"] >= rule.attempts:
        return JSONResponse({"detail": "Too many attempts. Try again later."}, 429)
    r = await one(
        c,
        """select u.id,u.email,u.password_hash,u.mfa_cipher,u.last_factor,u.temporary_until from users u left join customers org on org.id=u.customer_id where u.email=:e"""
        + ELIGIBLE
        + " for update of u",
        e=body.email.lower(),
    )

    async def failed():
        await run(
            c,
            "update login_attempts set failures=failures+1 where identity_hash=:k",
            k=identity_hash,
        )
        await audit(
            c,
            r or {},
            "failed login",
            r["id"] if r else "unrecognized account",
            result="failed",
        )
        return JSONResponse({"detail": "Invalid login or account unavailable"}, 401)

    if (
        not r
        or len(body.password.encode()) > 72
        or not await asyncio.to_thread(
            bcrypt.checkpw, body.password.encode(), r["password_hash"].encode()
        )
        or (r["temporary_until"] and r["temporary_until"] <= now())
    ):
        return await failed()
    if r["temporary_until"] and not body.replacement:
        return {"challenge": "replace"}
    if r["mfa_cipher"]:
        if not body.code:
            return {"challenge": "otp"}
        tick = match(r["mfa_cipher"], body.code, r["last_factor"])
        if tick is None:
            return await failed()
        await run(c, "update users set last_factor=:n where id=:i", n=tick, i=r["id"])
    if r["temporary_until"]:
        if body.password == body.replacement:
            fail(422, "Choose a different password")
        await run(
            c,
            "update users set password_hash=:h,temporary_until=null where id=:i",
            i=r["id"],
            h=await password(body.replacement, c),
        )
        await audit(c, r, "replace temporary password", r["id"])
    await run(c, "delete from login_attempts where identity_hash=:k", k=identity_hash)
    key = secret()
    ttl = 3600 * await scalar(c, "select session_hours from system_settings")
    await run(c, "delete from sessions where expires<=now()")
    await run(
        c,
        "update users set last_login=now(),status='active',suspended_until=null where id=:i",
        i=r["id"],
    )
    await run(
        c,
        "insert into sessions(digest,user_id,expires,agent) values(:d,:i,now()+:ttl * interval '1 second',:ua)",
        d=digest(key),
        i=r["id"],
        ttl=ttl,
        ua=request.headers.get("user-agent", "")[:240],
    )
    response.set_cookie(
        "access_token",
        key,
        httponly=True,
        samesite="strict",
        secure=os.getenv("COOKIE_SECURE", "true") == "true",
        max_age=ttl,
    )
    await audit(c, r, "login", r["id"])
    return dict(
        user=await lookup(c, key, True),
        **({} if production() or request.headers.get("origin") else {"token": key}),
    )


@router.get("/auth/me")
async def me(u=Depends(auth)):
    return u


@router.post("/auth/logout")
async def logout(request: Request, response: Response, c=Depends(db)):
    key = token(request)
    u = await lookup(c, key)
    await run(c, "delete from sessions where digest=:d", d=digest(key))
    if u:
        await audit(c, u, "logout", u["id"])
    response.delete_cookie("access_token")
    return {"ok": True}


@router.put("/me/profile")
async def profile(b: Contact, req: Request, c=Depends(db), u=Depends(auth)):
    check_picture(b.picture)
    await run(
        c,
        "update users set name=:n,profile=profile || cast(:p as jsonb) where id=:i",
        n=b.name,
        p=js(b.model_dump(exclude={"name"})),
        i=u["id"],
    )
    await audit(c, u, "update profile", u["id"])
    return await lookup(c, token(req), True)


@router.put("/me/preferences")
async def preferences(b: Preferences, req: Request, c=Depends(db), u=Depends(auth)):
    for site_id, dashboard in b.dashboards.items():
        scope(u, site_id)
        if dashboard.screen:
            require(u, "mimics.view")
            screen(u, dashboard.screen)
            if not await scalar(
                c,
                "select 1 from mimics where id=:m and site_id=:s and published is not null",
                m=dashboard.screen,
                s=site_id,
            ):
                dashboard.screen = None
        if dashboard.pins:
            valid = {
                r["id"]
                for r in await rows(
                    c,
                    "select id from tags where site_id=:s and id=any(:ids)",
                    s=site_id,
                    ids=dashboard.pins,
                )
            }
            dashboard.pins = [i for i in dashboard.pins if i in valid]
    if b.factory:
        scope(u, b.factory)
        if not await scalar(c, "select 1 from sites where id=:s", s=b.factory):
            fail(422, "Factory unavailable")
    if b.mimic:
        require(u, "mimics.view")
        screen(u, b.mimic)
        if not await scalar(
            c,
            "select 1 from mimics where id=:i and site_id=:s and published is not null",
            i=b.mimic,
            s=b.factory,
        ):
            fail(422, "Choose a published screen from the default factory")
    await run(
        c,
        "update users set preferences=:p where id=:i",
        p=js(b.model_dump(exclude_none=True)),
        i=u["id"],
    )
    await audit(c, u, "personal settings", u["id"])
    return await lookup(c, token(req), True)


@router.put("/me/password")
async def change_password(b: Password, req: Request, c=Depends(db), u=Depends(auth)):
    if b.current == b.password:
        fail(422, "Choose a different password")
    h = await scalar(
        c, "select password_hash from users where id=:i for update", i=u["id"]
    )
    if len(b.current.encode()) > 72 or not await asyncio.to_thread(
        bcrypt.checkpw, b.current.encode(), h.encode()
    ):
        fail(403, "Current password is incorrect")
    await run(
        c,
        "update users set password_hash=:h where id=:i",
        h=await password(b.password, c),
        i=u["id"],
    )
    await run(
        c,
        "delete from sessions where user_id=:i and digest<>:d",
        i=u["id"],
        d=digest(token(req)),
    )
    await audit(c, u, "change password", u["id"])
    return {"ok": True}


def delegate(u, role, customer, sites, wide, permissions, screens):
    if root(u):
        return True
    return bool(
        u["customer_id"]
        and customer == u["customer_id"]
        and role not in ROOTS
        and (not wide or u["all_sites"])
        and set(sites) <= set(u["site_ids"])
        and (wide or sites)
        and not any(p.startswith("users.") for p in permissions)
        and set(permissions) <= set(u["permissions"])
        and (
            u["screen_ids"] is None
            or (screens is not None and set(screens) <= set(u["screen_ids"]))
        )
    )


def permitted(u, v):
    return delegate(
        u,
        v["role"],
        v["customer_id"],
        v["site_ids"],
        v["all_sites"],
        v["permissions"],
        v["screen_ids"],
    )


async def target(c, u, i):
    v = identity(await one(c, USER_QUERY + " where u.id=:i", i=i))
    if not v or not permitted(u, v):
        fail(403, "Account outside your administration scope")
    return v


async def lock(c):
    # Serialize changes affecting delegation and the final active administrator.
    await run(c, "select pg_advisory_xact_lock(479207)")


async def keep_admin(c):
    if not await scalar(
        c,
        "select exists(select 1 from users where role in ('super_admin','admin') and status='active')",
    ):
        fail(409, "At least one active Super Admin is required")


@router.get("/users")
async def users(
    site_id: str = "",
    q: str = "",
    role: str = "",
    status: str = "",
    customer_id: str = "",
    sort: str = "name",
    desc: bool = False,
    page: int = Query(1, ge=1),
    size: int | None = Query(None, ge=1, le=100),
    c=Depends(db),
    u=Depends(auth),
):
    require(u, "users.view")
    if site_id:
        scope(u, site_id)
    clauses = ["true"]
    args = {}
    if not root(u):
        clauses.append("u.customer_id=:org")
        args["org"] = u["customer_id"]
    if q.strip():
        clauses.append(
            "(u.name ilike :search or u.email ilike :search or (u.profile-'picture')::text ilike :search)"
        )
        args["search"] = "%" + q.strip() + "%"
    for key, val in [("role", role), ("customer_id", customer_id)]:
        if val:
            clauses.append(f"u.{key}=:{key}")
            args[key] = val
    cols = {
        "name": "lower(u.name)",
        "last_login": "u.last_login",
        "created_at": "u.created_at",
        "role": "u.role",
        "email": "u.email",
        "status": "status",
        "active_sessions": "active_sessions",
    }
    sql = (
        USER_QUERY
        + " where "
        + " and ".join(clauses)
        + " order by "
        + cols.get(sort, "lower(u.name)")
        + (" desc" if desc else " asc")
        + " nulls last,u.id"
    )
    if root(u) and size:
        filtered = (
            " from ("
            + sql
            + ") roster where (:status='' or roster.status=:status) and (:factory='' or :factory=any(site_ids))"
        )
        args.update(status=status, factory=site_id)
        total = await scalar(c, "select count(*)" + filtered, **args)
        result = await rows(
            c,
            "select *" + filtered + " limit :n offset :off",
            n=size,
            off=(page - 1) * size,
            **args,
        )
        return {"total": total, "items": [identity(x) for x in result]}
    records = [identity(v) for v in await rows(c, sql, **args)]
    visible = [
        v
        for v in records
        if permitted(u, v)
        and (not status or v["status"] == status)
        and (not site_id or site_id in v["site_ids"])
    ]
    return (
        visible
        if not size
        else dict(items=visible[(page - 1) * size : page * size], total=len(visible))
    )


@router.post("/auth/register")
@router.put("/users/{user_id}")
async def save(body: User, user_id: str | None = None, u=Depends(auth), c=Depends(db)):
    require(u, "users.edit" if user_id else "users.create")
    await lock(c)
    i = user_id or uid()
    prior = await target(c, u, i) if user_id else None
    if i == u["id"]:
        fail(409, "Use My Profile for your own account")
    if (
        prior
        and prior["customer_id"]
        and body.customer_id
        and body.customer_id != prior["customer_id"]
    ):
        fail(409, "Archive this identity and create a new one for the other customer")
    if prior and prior["status"] == "archived":
        fail(409, "Archived accounts are immutable")
    if body.status == "archived":
        require(u, "users.delete")
    if prior and (
        body.password
        or body.status != prior["status"]
        or body.role != prior["role"]
        or set(body.site_ids) != set(prior["site_ids"])
        or body.screen_ids != prior["screen_ids"]
        or body.all_sites != prior["all_sites"]
        or body.can_ack != prior["can_ack"]
        or body.overrides != prior["overrides"]
        or body.customer_id != prior["customer_id"]
    ):
        require(u, "users.manage")
    if body.status == "suspended" and (
        not body.suspended_until
        or not body.suspended_until.tzinfo
        or body.suspended_until <= now()
    ):
        fail(422, "Select a future suspension end time")
    role = await one(c, "select * from roles where name=:r", r=body.role)
    if not role:
        fail(422, "Unknown role")
    validate_permissions(body.overrides)
    if body.role == "client" and "can_ack" not in body.model_fields_set:
        body.can_ack = bool(prior and prior["can_ack"])
    if body.overrides and not root(u):
        fail(403, "Only Super Admin can set individual overrides")
    sites = set(body.site_ids)
    customers = await rows(
        c, "select id,customer_id from sites where id=any(:ids)", ids=list(sites)
    )
    if len(customers) != len(sites):
        fail(422, "Unknown factory")
    customer = body.customer_id or (customers[0]["customer_id"] if customers else None)
    if (
        prior
        and prior["customer_id"]
        and customer != prior["customer_id"]
        and body.role not in ROOTS
    ):
        fail(409, "Cannot transfer an account between customers")
    if body.role in ROOTS:
        admin(u)
        customer = None
        sites.clear()
        body.all_sites = False
        body.screen_ids = None
        body.overrides = {}
    else:
        if not customer or any(x["customer_id"] != customer for x in customers):
            fail(422, "Choose factories belonging to one customer")
        if body.all_sites:
            sites = {
                r["id"]
                for r in await rows(
                    c, "select id from sites where customer_id=:id", id=customer
                )
            }
    effective = resolve(body.role, role["permissions"], body.overrides, body.can_ack)
    if not delegate(
        u, body.role, customer, sites, body.all_sites, effective, body.screen_ids
    ):
        fail(403, "Cannot delegate this access")
    if body.screen_ids and await scalar(
        c,
        "select count(*) from mimics where id=any(:ids) and site_id=any(:sites)",
        ids=body.screen_ids,
        sites=list(sites),
    ) != len(set(body.screen_ids)):
        fail(422, "Screen outside assigned factories")
    check_picture(body.picture)
    email = body.email or (prior and prior["email"])
    if not email:
        fail(422, "Email required")
    profile = body.model_dump(
        include={"mobile", "picture", "designation", "department", "employee_id"}
    )
    if body.password:
        temporary = body.temporary or production() or bool(prior)
    if not prior:
        await run(
            c,
            "insert into users(id,name,email,password_hash,role) values(:i,:n,:e,:h,:r)",
            i=i,
            n=body.name,
            e=email.lower(),
            h=await password(body.password, c),
            r=body.role,
        )
    elif body.password:
        await run(
            c,
            "update users set password_hash=:h where id=:i",
            h=await password(body.password, c),
            i=i,
        )
        await audit(c, u, "reset password", i, subject=i)
    await run(
        c,
        """update users set name=:n,email=:e,profile=:profile,role=:r,can_ack=:ack,customer_id=:org,all_sites=:wide,
        screen_ids=:screens,status=:status,suspended_until=:until,overrides=:overrides where id=:i""",
        i=i,
        n=body.name,
        e=email.lower(),
        profile=js(profile),
        r=body.role,
        ack=body.can_ack,
        org=customer,
        wide=body.all_sites,
        screens=body.screen_ids,
        status=body.status,
        until=body.suspended_until if body.status == "suspended" else None,
        overrides=js(body.overrides),
    )
    if body.password:
        await run(
            c,
            "update users set temporary_until=case when :temp then now()+:h*interval '1 hour' end where id=:i",
            i=i,
            temp=temporary,
            h=(await policy(c)).temporary_hours,
        )
        await run(
            c,
            "delete from login_attempts where identity_hash=:k",
            k=digest(email.lower()),
        )
    await run(c, "delete from user_sites where user_id=:i", i=i)
    if not body.all_sites:
        for s in sites:
            await run(c, "insert into user_sites values(:i,:s)", i=i, s=s)
    await run(c, "delete from sessions where user_id=:i", i=i)
    await keep_admin(c)
    action = (
        "create user"
        if not prior
        else "account " + body.status
        if prior["status"] != body.status
        else "update user"
    )
    await audit(
        c,
        u,
        action,
        i,
        subject=i,
        before=prior,
        after={
            **body.model_dump(exclude={"password"}),
            "customer_id": customer,
            "site_ids": sorted(sites),
        },
    )
    return await target(c, u, i)


@router.delete("/users/{i}")
async def archive(i: str, u=Depends(auth), c=Depends(db)):
    require(u, "users.delete")
    await lock(c)
    await target(c, u, i)
    if i == u["id"]:
        fail(409, "Cannot archive your own account")
    await run(
        c, "update users set status='archived',suspended_until=null where id=:i", i=i
    )
    await keep_admin(c)
    await run(c, "delete from sessions where user_id=:i", i=i)
    await audit(c, u, "archive user", i, subject=i)
    return {"ok": True}


async def person(c, u, i, manage=False):
    if i == "me" or i == u["id"]:
        return u["id"]
    require(u, "users.manage" if manage else "users.view")
    await target(c, u, i)
    return i


@router.get("/users/{i}/sessions")
async def sessions(i: str, req: Request, u=Depends(auth), c=Depends(db)):
    return await rows(
        c,
        "select id,agent,created_at,expires,digest=:d as current from sessions where user_id=:i and expires>now() order by created_at desc",
        i=await person(c, u, i),
        d=digest(token(req)),
    )


@router.delete("/users/{i}/sessions")
async def revoke(i: str, session: str = "", u=Depends(auth), c=Depends(db)):
    i = await person(c, u, i, True)
    await run(
        c,
        "delete from sessions where user_id=:i and (:sid='' or id::text=:sid)",
        i=i,
        sid=session,
    )
    await audit(c, u, "revoke sessions", i, subject=i)
    return {"ok": True}


@router.get("/users/{i}/history")
async def history(
    i: str,
    login: bool = False,
    offset: int = Query(0, ge=0),
    u=Depends(auth),
    c=Depends(db),
):
    i = await person(c, u, i)
    return await rows(
        c,
        """select id,ts,actor,action,resource from audit_log where (actor_id=:i or subject_id=:i)
        and (:all or site_id is null or site_id=any(:sites)) and (not :login or action in ('login','failed login','logout')) order by id desc limit 100 offset :off""",
        i=i,
        all=root(u),
        sites=u["site_ids"],
        login=login,
        off=offset,
    )


@router.get("/roles")
async def roles(u=Depends(auth), c=Depends(db)):
    if not root(u):
        require(u, "users.view", "roles.view")
    data = await rows(c, "select * from roles order by builtin desc,label")
    for r in data:
        r["permissions"] = sorted(resolve(r["name"], r["permissions"], {}, True))
    if not root(u):
        data = [
            r
            for r in data
            if r["name"] not in ROOTS
            and set(r["permissions"]) <= set(u["permissions"])
            and not any(g.startswith("users.") for g in r["permissions"])
        ]
    return dict(roles=data, modules=MODULES, actions=ACTIONS)


@router.post("/roles")
@router.put("/roles/{name}")
async def save_role(b: Role, name: str | None = None, u=Depends(auth), c=Depends(db)):
    admin(u)
    await lock(c)
    validate_permissions(b.permissions)
    key = name or uid()
    prior = await one(c, "select permissions from roles where name=:i", i=key)
    if name:
        if not await scalar(
            c, "select 1 from roles where name=:key and not builtin", key=name
        ):
            fail(403, "Built-in roles are protected")
        await run(
            c,
            "update roles set label=:label,permissions=:p where name=:key",
            key=name,
            label=b.label.strip(),
            p=list(b.permissions),
        )
        await run(
            c,
            "delete from sessions where user_id in (select id from users where role=:key)",
            key=name,
        )
    else:
        await run(
            c,
            "insert into roles(name,label,permissions,builtin) values(:key,:label,:p,false)",
            key=key,
            label=b.label.strip(),
            p=list(b.permissions),
        )
    await audit(
        c,
        u,
        "save role",
        b.label,
        before=prior,
        after={"permissions": sorted(b.permissions)},
    )
    return dict(name=key, label=b.label, permissions=b.permissions)


@router.delete("/roles/{key}")
async def remove_role(key: str, u=Depends(auth), c=Depends(db)):
    admin(u)
    if not (
        await run(c, "delete from roles where name=:k and not builtin", k=key)
    ).rowcount:
        fail(403, "Built-in roles are protected")
    await audit(c, u, "delete role", key)
    return {"ok": True}


@router.get("/users/screens")
async def assignable(site_id: str, u=Depends(auth), c=Depends(db)):
    require(u, "users.view")
    scope(u, site_id)
    return await rows(
        c,
        "select id,draft->>'name' name from mimics where site_id=:s and (:all or id=any(:ids)) order by name",
        s=site_id,
        all=root(u) or u["screen_ids"] is None,
        ids=u["screen_ids"] or [],
    )
