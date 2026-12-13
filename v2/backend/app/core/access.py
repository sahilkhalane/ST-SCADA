"""Permission catalogue. An explicit per-user decision overrides the role grant."""

from fastapi import HTTPException

MODULES = [
    "dashboard",
    "mimics",
    "designer",
    "alarms",
    "trends",
    "reports",
    "customers",
    "sites",
    "devices",
    "tags",
    "ingestion",
    "users",
    "roles",
    "settings",
    "audit",
    "backups",
    "diagnostics",
]
ACTIONS = [
    "view",
    "create",
    "edit",
    "delete",
    "export",
    "import",
    "acknowledge",
    "configure",
    "publish",
    "manage",
]
ALL = {f"{m}.{a}" for m in MODULES for a in ACTIONS}
ROOTS = {"admin", "super_admin"}
MONITOR = {
    "dashboard.view",
    "mimics.view",
    "alarms.view",
    "trends.view",
    "reports.view",
    "reports.export",
    "trends.export",
}
OPERATOR = MONITOR | {"alarms.acknowledge"}
ENGINEER = (
    OPERATOR
    | {
        f"{m}.{a}"
        for m in ["designer", "devices", "tags"]
        for a in ["view", "create", "edit", "delete", "configure"]
    }
    | {
        "tags.import",
        "tags.export",
        "designer.import",
        "designer.export",
        "designer.publish",
        "ingestion.view",
        "ingestion.configure",
    }
)
PLANT = ENGINEER | {
    "users.view",
    "users.create",
    "users.edit",
    "users.manage",
    "users.delete",
    "ingestion.manage",
    "sites.view",
}
DEFAULTS = {
    "admin": ALL,
    "super_admin": ALL,
    "client": MONITOR | {"alarms.acknowledge"},
    "viewer": MONITOR,
    "operator": OPERATOR,
    "engineer": ENGINEER,
    "plant_admin": PLANT,
    "customer_admin": PLANT
    | {
        "sites.create",
        "sites.edit",
        "sites.delete",
        "customers.view",
        "customers.edit",
        "audit.view",
    },
}
LIVE = (
    "dashboard.view",
    "mimics.view",
    "designer.view",
    "trends.view",
    "alarms.view",
    "devices.view",
    "tags.view",
)


def root(u):
    return u["role"] in ROOTS


def resolve(role, grants, overrides, ack):
    if role in ROOTS:
        return ALL
    p = set(DEFAULTS.get(role, ()) if grants is None else grants)
    for key, val in overrides.items():
        if val:
            p.add(key)
        else:
            p.discard(key)
    if not ack:
        p.discard("alarms.acknowledge")
    return {grant for grant in p if grant.split(".")[0] + ".view" in p}


def can(u, *grants):
    return root(u) or any(x in u["permissions"] for x in grants)


def require(u, *grants):
    if not can(u, *grants):
        raise HTTPException(403, "Permission required")


def screen(u, i):
    if not root(u) and u.get("screen_ids") is not None and i not in u["screen_ids"]:
        raise HTTPException(403, "Screen access denied")


def validate_permissions(p):
    if set(p) - ALL:
        raise HTTPException(422, "Unknown permission")
