from dotenv import load_dotenv
from pathlib import Path

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

import os
import uuid
import math
import random
import asyncio
import logging
from datetime import datetime, timezone, timedelta
from typing import List, Optional, Literal, Dict, Any

import bcrypt
import jwt
from fastapi import FastAPI, APIRouter, HTTPException, Depends, Request, Response, Query, WebSocket, WebSocketDisconnect
from fastapi.security import HTTPBearer
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel, Field, EmailStr


# =================== ENV / DB ===================
MONGO_URL = os.environ['MONGO_URL']
DB_NAME = os.environ['DB_NAME']
JWT_SECRET = os.environ['JWT_SECRET']
JWT_ALG = "HS256"
ACCESS_TTL_MIN = 60 * 24  # 24h for SCADA operator convenience

mongo_client = AsyncIOMotorClient(MONGO_URL)
db = mongo_client[DB_NAME]

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
log = logging.getLogger("scada")

app = FastAPI(title="SCADA Backend")
api = APIRouter(prefix="/api")


class WSManager:
    def __init__(self):
        self.active: List[WebSocket] = []
    async def connect(self, ws: WebSocket):
        await ws.accept()
        self.active.append(ws)
    def disconnect(self, ws: WebSocket):
        if ws in self.active:
            self.active.remove(ws)
    async def broadcast(self, msg: dict):
        dead = []
        for ws in self.active:
            try:
                await ws.send_json(msg)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)

ws_manager = WSManager()


# =================== UTILS ===================
def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()


def verify_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode(), hashed.encode())
    except Exception:
        return False


def create_access_token(user_id: str, email: str, role: str) -> str:
    payload = {
        "sub": user_id,
        "email": email,
        "role": role,
        "exp": now_utc() + timedelta(minutes=ACCESS_TTL_MIN),
        "type": "access",
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALG)


bearer = HTTPBearer(auto_error=False)


async def get_current_user(request: Request) -> dict:
    token = request.cookies.get("access_token")
    if not token:
        auth = request.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            token = auth[7:]
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALG])
        if payload.get("type") != "access":
            raise HTTPException(status_code=401, detail="Invalid token type")
        user = await db.users.find_one({"id": payload["sub"]}, {"_id": 0, "password_hash": 0})
        if not user:
            raise HTTPException(status_code=401, detail="User not found")
        return user
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")


async def require_admin(user: dict = Depends(get_current_user)) -> dict:
    """Super admin OR plant admin can perform config actions (create/update tags, devices, mimics)."""
    if user.get("role") not in ("super_admin", "plant_admin", "admin"):
        raise HTTPException(status_code=403, detail="Admin only")
    return user


async def require_super_admin(user: dict = Depends(get_current_user)) -> dict:
    """Only super admin can manage users and sites."""
    if user.get("role") not in ("super_admin", "admin"):
        raise HTTPException(status_code=403, detail="Super admin only")
    return user


def user_site_ids(user: dict) -> Optional[List[str]]:
    """Return list of site_ids the user is scoped to, or None (unrestricted for super_admin)."""
    role = user.get("role")
    if role in ("super_admin", "admin"):
        return None
    ids = user.get("site_ids") or ([user["site_id"]] if user.get("site_id") else [])
    return [i for i in ids if i]


def scope_site_query(user: dict, extra_site_id: Optional[str] = None) -> Dict[str, Any]:
    """Build a Mongo filter constrained to the user's accessible sites."""
    ids = user_site_ids(user)
    q: Dict[str, Any] = {}
    if ids is not None:
        q["site_id"] = {"$in": ids} if not extra_site_id else extra_site_id
        if extra_site_id and extra_site_id not in ids:
            q["site_id"] = "__none__"   # no results
    elif extra_site_id:
        q["site_id"] = extra_site_id
    return q


# =================== MODELS ===================
class RegisterIn(BaseModel):
    email: EmailStr
    password: str
    name: str
    role: Literal["super_admin", "plant_admin", "client"] = "client"
    site_ids: List[str] = []


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class SiteIn(BaseModel):
    name: str
    customer: str
    location: Optional[str] = ""
    description: Optional[str] = ""


class DeviceIn(BaseModel):
    site_id: str
    name: str
    device_type: str = "PLC"
    protocol: str = "Modbus"
    address: Optional[str] = ""
    status: Literal["online", "offline", "warning"] = "online"
    external_id: Optional[str] = ""
    # Server-side connector config
    connector: Literal["none", "modbus_tcp", "opcua"] = "none"
    host: Optional[str] = ""
    port: Optional[int] = 502
    unit_id: Optional[int] = 1
    opcua_url: Optional[str] = ""
    poll_interval_ms: Optional[int] = 1000


class TagIn(BaseModel):
    device_id: str
    site_id: str
    name: str
    unit: str = ""
    tag_type: Literal["analog", "digital"] = "analog"
    min_value: float = 0.0
    max_value: float = 100.0
    sim_pattern: Literal["sine", "random", "walk", "bool"] = "sine"
    warning_low: Optional[float] = None
    warning_high: Optional[float] = None
    critical_low: Optional[float] = None
    critical_high: Optional[float] = None
    param_name: Optional[str] = ""
    scale: float = 1.0
    offset: float = 0.0
    # Modbus
    register_address: Optional[int] = None
    register_type: Literal["holding", "input", "coil", "discrete"] = "holding"
    register_count: int = 1
    # OPC-UA
    opcua_node_id: Optional[str] = ""


class SettingsIn(BaseModel):
    simulator_enabled: Optional[bool] = None


class MimicIn(BaseModel):
    site_id: str
    name: str
    background_url: Optional[str] = ""
    widgets: List[Dict[str, Any]] = []
    bg_opacity: Optional[float] = 0.55
    bg_width: Optional[int] = 0
    bg_height: Optional[int] = 0


class AlarmAck(BaseModel):
    note: Optional[str] = ""


# =================== STARTUP ===================
@app.on_event("startup")
async def startup():
    # Indexes
    await db.users.create_index("email", unique=True)
    await db.users.create_index("id", unique=True)
    await db.sites.create_index("id", unique=True)
    await db.devices.create_index("id", unique=True)
    await db.devices.create_index("site_id")
    await db.devices.create_index("external_id")
    await db.tags.create_index("id", unique=True)
    await db.tags.create_index("site_id")
    await db.tags.create_index("device_id")
    await db.readings.create_index([("tag_id", 1), ("ts", -1)])
    await db.readings.create_index([("site_id", 1), ("ts", -1)])
    await db.readings.create_index("ts")
    await db.alarms.create_index([("ts", -1)])
    await db.alarms.create_index([("site_id", 1), ("active", 1)])
    await db.mimics.create_index("id", unique=True)
    await db.mimics.create_index("site_id")
    await db.images.create_index("id", unique=True)
    await db.ingest_log.create_index([("ts", -1)])

    # Seed admin
    admin_email = os.environ.get("ADMIN_EMAIL", "admin@scada.io")
    admin_pw = os.environ.get("ADMIN_PASSWORD", "admin123")
    existing = await db.users.find_one({"email": admin_email})
    if not existing:
        await db.users.insert_one({
            "id": str(uuid.uuid4()),
            "email": admin_email,
            "name": "System Admin",
            "role": "super_admin",
            "site_ids": [],
            "password_hash": hash_password(admin_pw),
            "created_at": now_utc().isoformat(),
        })
        log.info(f"Seeded super admin: {admin_email}")
    else:
        if not verify_password(admin_pw, existing["password_hash"]):
            await db.users.update_one({"email": admin_email}, {"$set": {"password_hash": hash_password(admin_pw)}})
        # Upgrade legacy "admin" role to super_admin
        if existing.get("role") == "admin":
            await db.users.update_one({"email": admin_email}, {"$set": {"role": "super_admin"}})

    # Migrate legacy users: role admin→super_admin, site_id→site_ids
    async for u in db.users.find({}):
        upd = {}
        if u.get("role") == "admin":
            upd["role"] = "super_admin"
        if "site_ids" not in u:
            sid = u.get("site_id")
            upd["site_ids"] = [sid] if sid else []
        if upd:
            await db.users.update_one({"id": u["id"]}, {"$set": upd})

    # Seed demo data if none
    if await db.sites.count_documents({}) == 0:
        await seed_demo_data()

    # Seed settings doc
    if not await db.settings.find_one({"id": "global"}):
        await db.settings.insert_one({"id": "global", "simulator_enabled": True})

    # Migrate legacy mimics that embed base64 in background_url (perf fix)
    await migrate_mimic_background_images()

    # Start simulator
    asyncio.create_task(simulator_loop())
    asyncio.create_task(connector_loop())
    log.info("SCADA backend ready")


async def migrate_mimic_background_images():
    """Move any base64 data URLs stored in mimics.background_url into the images
    collection and replace the field with a short /api/images/{id} URL.
    This preserves the background image while making the mimics list endpoint fast."""
    try:
        cursor = db.mimics.find({"background_url": {"$regex": "^data:image/"}}, {"id": 1, "background_url": 1})
        migrated = 0
        async for m in cursor:
            data = m.get("background_url") or ""
            mime, raw = _parse_data_url(data)
            if not raw:
                # Corrupt — clear it so list stays small
                await db.mimics.update_one({"id": m["id"]}, {"$set": {"background_url": ""}})
                continue
            img_id = str(uuid.uuid4())
            await db.images.insert_one({
                "id": img_id,
                "mime": mime,
                "bytes": raw,
                "size": len(raw),
                "uploaded_by": "migration",
                "ts": now_utc().isoformat(),
            })
            await db.mimics.update_one(
                {"id": m["id"]},
                {"$set": {"background_url": f"/api/images/{img_id}"}},
            )
            migrated += 1
        if migrated:
            log.info(f"Migrated {migrated} mimic background images to /api/images/*")
    except Exception as e:
        log.warning(f"Mimic bg migration skipped: {e}")


async def get_settings() -> dict:
    s = await db.settings.find_one({"id": "global"}, {"_id": 0})
    return s or {"id": "global", "simulator_enabled": True}


async def seed_demo_data():
    site_id = str(uuid.uuid4())
    await db.sites.insert_one({
        "id": site_id, "name": "Demo Plant A", "customer": "Acme Industries",
        "location": "Detroit, MI", "description": "Demo manufacturing plant for showcase.",
        "created_at": now_utc().isoformat(),
    })
    # Create demo client user bound to this site
    await db.users.insert_one({
        "id": str(uuid.uuid4()),
        "email": "client@scada.io",
        "name": "Plant Operator",
        "role": "client",
        "site_ids": [site_id],
        "password_hash": hash_password("client123"),
        "created_at": now_utc().isoformat(),
    })
    # Devices
    plc_id = str(uuid.uuid4())
    gw_id = str(uuid.uuid4())
    await db.devices.insert_many([
        {"id": plc_id, "site_id": site_id, "name": "PLC-01", "device_type": "PLC",
         "protocol": "Modbus", "address": "192.168.1.10", "status": "online",
         "external_id": "1",
         "created_at": now_utc().isoformat()},
        {"id": gw_id, "site_id": site_id, "name": "Gateway-01", "device_type": "Gateway",
         "protocol": "MQTT", "address": "192.168.1.20", "status": "online",
         "external_id": "2",
         "created_at": now_utc().isoformat()},
    ])
    # Tags
    tags = [
        ("Boiler Temperature", "°C", "analog", 0, 200, "sine", 40, 160, 20, 180),
        ("Boiler Pressure", "bar", "analog", 0, 10, "walk", 1, 8, 0.5, 9),
        ("Flow Rate Line A", "L/min", "analog", 0, 500, "sine", 100, 450, 50, 480),
        ("Tank Level", "%", "analog", 0, 100, "walk", 20, 90, 10, 95),
        ("Motor RPM", "rpm", "analog", 0, 3000, "sine", 500, 2700, 200, 2900),
        ("Vibration", "mm/s", "analog", 0, 20, "random", 2, 14, 1, 18),
        ("Coolant Flow", "L/min", "analog", 0, 300, "sine", 60, 260, 30, 280),
        ("Power Consumption", "kW", "analog", 0, 500, "walk", 50, 400, 20, 450),
        ("Emergency Stop", "", "digital", 0, 1, "bool", None, None, None, None),
        ("Pump Running", "", "digital", 0, 1, "bool", None, None, None, None),
    ]
    docs = []
    for i, (name, unit, t, lo, hi, pat, wl, wh, cl, ch) in enumerate(tags):
        docs.append({
            "id": str(uuid.uuid4()),
            "device_id": plc_id if i < 7 else gw_id,
            "site_id": site_id,
            "name": name, "unit": unit, "tag_type": t,
            "min_value": lo, "max_value": hi, "sim_pattern": pat,
            "warning_low": wl, "warning_high": wh,
            "critical_low": cl, "critical_high": ch,
            "param_name": f"P{i+1}",
            "scale": 1.0, "offset": 0.0,
            "current_value": (lo + hi) / 2 if t == "analog" else 0,
            "current_status": "normal",
            "created_at": now_utc().isoformat(),
        })
    await db.tags.insert_many(docs)
    log.info(f"Seeded demo site {site_id} with {len(docs)} tags")


# =================== SIMULATOR ===================
_sim_t = 0


async def simulator_loop():
    global _sim_t
    while True:
        try:
            settings = await get_settings()
            if not settings.get("simulator_enabled", True):
                await asyncio.sleep(2)
                continue
            _sim_t += 1
            tags = await db.tags.find({}, {"_id": 0}).to_list(2000)
            ts = now_utc()
            readings = []
            alarms_to_add = []
            for tag in tags:
                lo, hi = tag["min_value"], tag["max_value"]
                pat = tag["sim_pattern"]
                tt = tag["tag_type"]
                if tt == "digital" or pat == "bool":
                    # 95% on
                    val = 1.0 if random.random() < 0.95 else 0.0
                elif pat == "sine":
                    span = hi - lo
                    val = lo + span * (0.5 + 0.45 * math.sin(_sim_t / 12.0 + hash(tag["id"]) % 7))
                    val += random.uniform(-span * 0.02, span * 0.02)
                elif pat == "walk":
                    prev = tag.get("current_value", (lo + hi) / 2)
                    step = (hi - lo) * 0.02
                    val = max(lo, min(hi, prev + random.uniform(-step, step)))
                else:  # random
                    val = random.uniform(lo, hi)

                # Status
                status = "normal"
                if tt == "analog":
                    cl, ch = tag.get("critical_low"), tag.get("critical_high")
                    wl, wh = tag.get("warning_low"), tag.get("warning_high")
                    if (cl is not None and val < cl) or (ch is not None and val > ch):
                        status = "critical"
                    elif (wl is not None and val < wl) or (wh is not None and val > wh):
                        status = "warning"

                val = round(val, 2)
                await db.tags.update_one({"id": tag["id"]}, {"$set": {
                    "current_value": val, "current_status": status, "last_update": ts.isoformat()
                }})
                readings.append({
                    "tag_id": tag["id"], "site_id": tag["site_id"],
                    "value": val, "status": status, "ts": ts.isoformat()
                })

                # Generate alarm on critical / warning (rate-limited: only if no active alarm in last 30s for same tag)
                if status in ("warning", "critical"):
                    recent = await db.alarms.find_one({
                        "tag_id": tag["id"], "active": True
                    })
                    if not recent:
                        alarms_to_add.append({
                            "id": str(uuid.uuid4()),
                            "tag_id": tag["id"],
                            "tag_name": tag["name"],
                            "site_id": tag["site_id"],
                            "severity": status,
                            "value": val,
                            "unit": tag.get("unit", ""),
                            "message": f"{tag['name']} = {val}{tag.get('unit','')} ({status.upper()})",
                            "ts": ts.isoformat(),
                            "active": True,
                            "acknowledged": False,
                            "ack_by": None,
                            "ack_at": None,
                        })
                else:
                    # Auto-clear active alarms for this tag if value returned to normal
                    await db.alarms.update_many(
                        {"tag_id": tag["id"], "active": True},
                        {"$set": {"active": False, "cleared_at": ts.isoformat()}}
                    )

            if readings:
                await db.readings.insert_many(readings)
                for r in readings:
                    await ws_manager.broadcast({"type": "tag_update", **r})
            if alarms_to_add:
                await db.alarms.insert_many(alarms_to_add)
                for a in alarms_to_add:
                    await ws_manager.broadcast({"type": "alarm_new", **a})

            # Prune readings older than 24h to keep DB light
            if _sim_t % 30 == 0:
                cutoff = (now_utc() - timedelta(hours=24)).isoformat()
                await db.readings.delete_many({"ts": {"$lt": cutoff}})
        except Exception as e:
            log.exception(f"simulator error: {e}")
        await asyncio.sleep(2)


# =================== AUTH ROUTES ===================
@api.post("/auth/login")
async def login(body: LoginIn, response: Response):
    email = body.email.lower().strip()
    user = await db.users.find_one({"email": email})
    if not user or not verify_password(body.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    token = create_access_token(user["id"], user["email"], user["role"])
    response.set_cookie("access_token", token, httponly=True, secure=False, samesite="lax",
                       max_age=ACCESS_TTL_MIN * 60, path="/")
    return {
        "token": token,
        "user": {k: v for k, v in user.items() if k not in ("_id", "password_hash")}
    }


@api.post("/auth/register")
async def register(body: RegisterIn, user: dict = Depends(require_super_admin)):
    email = body.email.lower().strip()
    if await db.users.find_one({"email": email}):
        raise HTTPException(status_code=400, detail="Email already exists")
    new_user = {
        "id": str(uuid.uuid4()),
        "email": email,
        "name": body.name,
        "role": body.role,
        "site_ids": body.site_ids or [],
        "password_hash": hash_password(body.password),
        "created_at": now_utc().isoformat(),
    }
    await db.users.insert_one(new_user)
    return {k: v for k, v in new_user.items() if k not in ("_id", "password_hash")}


@api.get("/auth/me")
async def me(user: dict = Depends(get_current_user)):
    return user


@api.post("/auth/logout")
async def logout(response: Response):
    response.delete_cookie("access_token", path="/")
    return {"ok": True}


@api.get("/users")
async def list_users(user: dict = Depends(require_super_admin)):
    users = await db.users.find({}, {"_id": 0, "password_hash": 0}).to_list(1000)
    return users


@api.delete("/users/{user_id}")
async def delete_user(user_id: str, user: dict = Depends(require_super_admin)):
    if user_id == user["id"]:
        raise HTTPException(status_code=400, detail="Cannot delete self")
    await db.users.delete_one({"id": user_id})
    return {"ok": True}


@api.put("/users/{user_id}")
async def update_user(user_id: str, body: Dict[str, Any], user: dict = Depends(require_super_admin)):
    allowed: Dict[str, Any] = {}
    if "name" in body and isinstance(body["name"], str):
        allowed["name"] = body["name"]
    if "role" in body:
        if body["role"] not in ("super_admin", "plant_admin", "client"):
            raise HTTPException(status_code=400, detail="Invalid role")
        allowed["role"] = body["role"]
    if "site_ids" in body:
        if not isinstance(body["site_ids"], list):
            raise HTTPException(status_code=400, detail="site_ids must be a list")
        # Filter to only existing site ids
        valid_ids = {s["id"] async for s in db.sites.find({}, {"id": 1})}
        allowed["site_ids"] = [i for i in body["site_ids"] if i in valid_ids]
    if body.get("password"):
        allowed["password_hash"] = hash_password(body["password"])
    if not allowed:
        return await db.users.find_one({"id": user_id}, {"_id": 0, "password_hash": 0})
    await db.users.update_one({"id": user_id}, {"$set": allowed})
    return await db.users.find_one({"id": user_id}, {"_id": 0, "password_hash": 0})


# =================== SITES ===================
@api.get("/sites")
async def list_sites(user: dict = Depends(get_current_user)):
    ids = user_site_ids(user)
    q = {} if ids is None else {"id": {"$in": ids}}
    return await db.sites.find(q, {"_id": 0}).to_list(500)


@api.post("/sites")
async def create_site(body: SiteIn, user: dict = Depends(require_super_admin)):
    doc = body.model_dump()
    doc["id"] = str(uuid.uuid4())
    doc["created_at"] = now_utc().isoformat()
    await db.sites.insert_one(doc)
    doc.pop("_id", None)
    return doc


@api.put("/sites/{site_id}")
async def update_site(site_id: str, body: SiteIn, user: dict = Depends(require_super_admin)):
    await db.sites.update_one({"id": site_id}, {"$set": body.model_dump()})
    site = await db.sites.find_one({"id": site_id}, {"_id": 0})
    return site


@api.delete("/sites/{site_id}")
async def delete_site(site_id: str, user: dict = Depends(require_super_admin)):
    await db.sites.delete_one({"id": site_id})
    await db.devices.delete_many({"site_id": site_id})
    await db.tags.delete_many({"site_id": site_id})
    await db.mimics.delete_many({"site_id": site_id})
    await db.readings.delete_many({"site_id": site_id})
    await db.alarms.delete_many({"site_id": site_id})
    return {"ok": True}


@api.post("/sites/{site_id}/purge")
async def purge_site_data(site_id: str, body: Optional[Dict[str, Any]] = None,
                          user: dict = Depends(require_super_admin)):
    """Delete sensor readings and/or alarms for a site (keeps site/devices/tags/mimics).
    Optional body: {before: ISO datetime} to only delete data older than that.
    Body flags: readings=true (default), alarms=true (default), ingest_log=false (default).
    """
    body = body or {}
    delete_readings = body.get("readings", True)
    delete_alarms = body.get("alarms", True)
    delete_ingest = body.get("ingest_log", False)
    before = body.get("before")
    q_base = {"site_id": site_id}
    if before:
        try:
            before_iso = datetime.fromisoformat(before.replace("Z", "+00:00")).isoformat()
            q_base["ts"] = {"$lt": before_iso}
        except Exception:
            raise HTTPException(400, "Invalid 'before' datetime")

    result = {"site_id": site_id, "deleted": {}}
    if delete_readings:
        r = await db.readings.delete_many(q_base)
        result["deleted"]["readings"] = r.deleted_count
    if delete_alarms:
        # alarms only cleared alarms (not active); or all when 'active_too'
        aq = dict(q_base)
        if not body.get("active_too"):
            aq["active"] = False
        a = await db.alarms.delete_many(aq)
        result["deleted"]["alarms"] = a.deleted_count
    if delete_ingest:
        # ingest_log has no site_id; skip site scoping unless global
        if before:
            i = await db.ingest_log.delete_many({"ts": {"$lt": q_base["ts"]["$lt"]}})
        else:
            i = await db.ingest_log.delete_many({})
        result["deleted"]["ingest_log"] = i.deleted_count
    return result


@api.get("/sites/{site_id}/stats")
async def site_stats(site_id: str, user: dict = Depends(get_current_user)):
    ids = user_site_ids(user)
    if ids is not None and site_id not in ids:
        raise HTTPException(403, "Forbidden")
    return {
        "readings": await db.readings.count_documents({"site_id": site_id}),
        "alarms": await db.alarms.count_documents({"site_id": site_id}),
        "active_alarms": await db.alarms.count_documents({"site_id": site_id, "active": True}),
        "tags": await db.tags.count_documents({"site_id": site_id}),
        "devices": await db.devices.count_documents({"site_id": site_id}),
    }


# =================== DEVICES ===================
@api.get("/devices")
async def list_devices(site_id: Optional[str] = None, user: dict = Depends(get_current_user)):
    q = scope_site_query(user, site_id)
    return await db.devices.find(q, {"_id": 0}).to_list(1000)


@api.post("/devices")
async def create_device(body: DeviceIn, user: dict = Depends(require_admin)):
    doc = body.model_dump()
    doc["id"] = str(uuid.uuid4())
    doc["created_at"] = now_utc().isoformat()
    await db.devices.insert_one(doc)
    doc.pop("_id", None)
    return doc


@api.put("/devices/{device_id}")
async def update_device(device_id: str, body: DeviceIn, user: dict = Depends(require_admin)):
    await db.devices.update_one({"id": device_id}, {"$set": body.model_dump()})
    return await db.devices.find_one({"id": device_id}, {"_id": 0})


@api.delete("/devices/{device_id}")
async def delete_device(device_id: str, user: dict = Depends(require_admin)):
    await db.devices.delete_one({"id": device_id})
    await db.tags.delete_many({"device_id": device_id})
    return {"ok": True}


# =================== TAGS ===================
@api.get("/tags")
async def list_tags(site_id: Optional[str] = None, device_id: Optional[str] = None,
                    user: dict = Depends(get_current_user)):
    q = scope_site_query(user, site_id)
    if device_id:
        q["device_id"] = device_id
    return await db.tags.find(q, {"_id": 0}).to_list(2000)


@api.get("/tags/{tag_id}")
async def get_tag(tag_id: str, user: dict = Depends(get_current_user)):
    tag = await db.tags.find_one({"id": tag_id}, {"_id": 0})
    if not tag:
        raise HTTPException(404, "Not found")
    ids = user_site_ids(user)
    if ids is not None and tag.get("site_id") not in ids:
        raise HTTPException(403, "Forbidden")
    return tag


@api.post("/tags")
async def create_tag(body: TagIn, user: dict = Depends(require_admin)):
    doc = body.model_dump()
    doc["id"] = str(uuid.uuid4())
    doc["current_value"] = (doc["min_value"] + doc["max_value"]) / 2
    doc["current_status"] = "normal"
    doc["created_at"] = now_utc().isoformat()
    await db.tags.insert_one(doc)
    doc.pop("_id", None)
    return doc


@api.put("/tags/{tag_id}")
async def update_tag(tag_id: str, body: TagIn, user: dict = Depends(require_admin)):
    await db.tags.update_one({"id": tag_id}, {"$set": body.model_dump()})
    return await db.tags.find_one({"id": tag_id}, {"_id": 0})


@api.delete("/tags/{tag_id}")
async def delete_tag(tag_id: str, user: dict = Depends(require_admin)):
    await db.tags.delete_one({"id": tag_id})
    await db.readings.delete_many({"tag_id": tag_id})
    return {"ok": True}


@api.get("/tags/{tag_id}/history")
async def tag_history(tag_id: str, minutes: int = 30,
                       start: Optional[str] = None, end: Optional[str] = None,
                       user: dict = Depends(get_current_user)):
    tag = await db.tags.find_one({"id": tag_id}, {"_id": 0})
    if not tag:
        raise HTTPException(404, "Not found")
    ids = user_site_ids(user)
    if ids is not None and tag.get("site_id") not in ids:
        raise HTTPException(403, "Forbidden")
    q = {"tag_id": tag_id}
    if start or end:
        ts_q = {}
        if start:
            try: ts_q["$gte"] = datetime.fromisoformat(start.replace("Z", "+00:00")).isoformat()
            except Exception: raise HTTPException(400, "Invalid start datetime")
        if end:
            try: ts_q["$lte"] = datetime.fromisoformat(end.replace("Z", "+00:00")).isoformat()
            except Exception: raise HTTPException(400, "Invalid end datetime")
        q["ts"] = ts_q
    else:
        q["ts"] = {"$gte": (now_utc() - timedelta(minutes=minutes)).isoformat()}
    readings = await db.readings.find(q, {"_id": 0}).sort("ts", 1).to_list(5000)
    return {"tag": tag, "readings": readings}


# =================== ALARMS ===================
@api.get("/alarms")
async def list_alarms(active_only: bool = False, limit: int = 200,
                      site_id: Optional[str] = None,
                      user: dict = Depends(get_current_user)):
    q = scope_site_query(user, site_id)
    if active_only:
        q["active"] = True
    return await db.alarms.find(q, {"_id": 0}).sort("ts", -1).to_list(limit)


@api.post("/alarms/{alarm_id}/ack")
async def ack_alarm(alarm_id: str, body: AlarmAck, user: dict = Depends(get_current_user)):
    res = await db.alarms.update_one({"id": alarm_id}, {"$set": {
        "acknowledged": True, "ack_by": user["email"],
        "ack_at": now_utc().isoformat(), "ack_note": body.note or ""
    }})
    if res.matched_count == 0:
        raise HTTPException(404, "Not found")
    return await db.alarms.find_one({"id": alarm_id}, {"_id": 0})


# =================== MIMICS ===================
import base64 as _b64


def _parse_data_url(data: str):
    """Return (mime, bytes) from a data:image/...;base64,... URL, else (None, None)."""
    if not data or not data.startswith("data:"):
        return None, None
    try:
        header, _, payload = data.partition(",")
        # header looks like: data:image/png;base64
        mime = header[5:].split(";")[0] or "image/png"
        raw = _b64.b64decode(payload)
        return mime, raw
    except Exception:
        return None, None


@api.post("/upload/image")
async def upload_image(body: Dict[str, Any], user: dict = Depends(require_admin)):
    """Store image (decoded bytes) and return a short public URL for use as CSS background."""
    data = body.get("data_url") or ""
    if not data.startswith("data:image/"):
        raise HTTPException(400, "Invalid image data URL")
    # Cap size at ~4MB (base64 string length)
    if len(data) > 4_500_000:
        raise HTTPException(400, "Image too large (max 4MB)")
    mime, raw = _parse_data_url(data)
    if not raw:
        raise HTTPException(400, "Invalid image data URL")
    img_id = str(uuid.uuid4())
    await db.images.insert_one({
        "id": img_id,
        "mime": mime,
        "bytes": raw,
        "size": len(raw),
        "uploaded_by": user["email"],
        "ts": now_utc().isoformat(),
    })
    return {"id": img_id, "url": f"/api/images/{img_id}"}


@api.get("/images/{image_id}")
async def get_image(image_id: str):
    """Serve stored image bytes. Public (UUIDs are unguessable) so CSS background-image works."""
    doc = await db.images.find_one({"id": image_id})
    if not doc:
        raise HTTPException(404, "Not found")
    mime = doc.get("mime") or "image/png"
    raw = doc.get("bytes")
    # Legacy: some old docs stored data_url string instead of bytes
    if raw is None:
        _m, _r = _parse_data_url(doc.get("data_url") or "")
        if _r is None:
            raise HTTPException(404, "Image data missing")
        mime, raw = (_m or mime), _r
    return Response(
        content=raw,
        media_type=mime,
        headers={"Cache-Control": "public, max-age=31536000, immutable"},
    )


@api.get("/mimics")
async def list_mimics(site_id: Optional[str] = None, user: dict = Depends(get_current_user)):
    q = scope_site_query(user, site_id)
    docs = await db.mimics.find(q, {"_id": 0}).to_list(200)
    # Safety: never ship base64 blobs in the list response (keeps page fast even if
    # migration hasn't touched a record yet). Full image is still fetched on GET /mimics/{id}.
    for d in docs:
        bg = d.get("background_url") or ""
        if isinstance(bg, str) and bg.startswith("data:"):
            d["background_url"] = ""
            d["background_pending_migration"] = True
    return docs


@api.get("/mimics/{mimic_id}")
async def get_mimic(mimic_id: str, user: dict = Depends(get_current_user)):
    m = await db.mimics.find_one({"id": mimic_id}, {"_id": 0})
    if not m:
        raise HTTPException(404, "Not found")
    ids = user_site_ids(user)
    if ids is not None and m.get("site_id") not in ids:
        raise HTTPException(403, "Forbidden")
    return m


@api.post("/mimics")
async def create_mimic(body: MimicIn, user: dict = Depends(require_admin)):
    doc = body.model_dump()
    doc["id"] = str(uuid.uuid4())
    doc["created_at"] = now_utc().isoformat()
    doc["updated_at"] = doc["created_at"]
    await db.mimics.insert_one(doc)
    doc.pop("_id", None)
    return doc


@api.put("/mimics/{mimic_id}")
async def update_mimic(mimic_id: str, body: MimicIn, user: dict = Depends(require_admin)):
    update = body.model_dump()
    update["updated_at"] = now_utc().isoformat()
    await db.mimics.update_one({"id": mimic_id}, {"$set": update})
    return await db.mimics.find_one({"id": mimic_id}, {"_id": 0})


@api.delete("/mimics/{mimic_id}")
async def delete_mimic(mimic_id: str, user: dict = Depends(require_admin)):
    await db.mimics.delete_one({"id": mimic_id})
    return {"ok": True}


# =================== DASHBOARD ===================
@api.get("/reports/all_tags")
async def report_all_tags(site_id: str, start: str, end: str,
                          user: dict = Depends(get_current_user)):
    """Consolidated report: wide-format matrix of all tags at each timestamp for a site."""
    ids = user_site_ids(user)
    if ids is not None and site_id not in ids:
        raise HTTPException(403, "Forbidden")
    try:
        start_iso = datetime.fromisoformat(start.replace("Z", "+00:00")).isoformat()
        end_iso = datetime.fromisoformat(end.replace("Z", "+00:00")).isoformat()
    except Exception:
        raise HTTPException(400, "Invalid date range")
    tags = await db.tags.find({"site_id": site_id}, {"_id": 0}).to_list(2000)
    tag_ids = [t["id"] for t in tags]
    readings = await db.readings.find(
        {"site_id": site_id, "tag_id": {"$in": tag_ids},
         "ts": {"$gte": start_iso, "$lte": end_iso}}, {"_id": 0}
    ).sort("ts", 1).to_list(20000)
    # Bucket by second → tag → value
    matrix: Dict[str, Dict[str, Any]] = {}
    for r in readings:
        row = matrix.setdefault(r["ts"], {"ts": r["ts"]})
        row[r["tag_id"]] = r["value"]
    rows = list(matrix.values())
    return {"tags": [{"id": t["id"], "name": t["name"], "unit": t.get("unit", "")} for t in tags],
            "rows": rows, "count": len(rows)}


@api.get("/dashboard/summary")
async def dashboard_summary(site_id: Optional[str] = None, user: dict = Depends(get_current_user)):
    q = scope_site_query(user, site_id)
    tags = await db.tags.find(q, {"_id": 0}).to_list(2000)
    devices = await db.devices.find(q, {"_id": 0}).to_list(500)
    active_alarms = await db.alarms.count_documents({**q, "active": True})
    critical = await db.alarms.count_documents({**q, "active": True, "severity": "critical"})
    warning = await db.alarms.count_documents({**q, "active": True, "severity": "warning"})
    return {
        "tag_count": len(tags),
        "device_count": len(devices),
        "devices_online": sum(1 for d in devices if d.get("status") == "online"),
        "active_alarms": active_alarms,
        "critical_alarms": critical,
        "warning_alarms": warning,
        "normal_tags": sum(1 for t in tags if t.get("current_status") == "normal"),
        "warning_tags": sum(1 for t in tags if t.get("current_status") == "warning"),
        "critical_tags": sum(1 for t in tags if t.get("current_status") == "critical"),
    }


@app.websocket("/api/ws")
async def websocket_endpoint(websocket: WebSocket):
    await ws_manager.connect(websocket)
    try:
        await websocket.send_json({"type": "hello", "ts": now_utc().isoformat()})
        while True:
            await asyncio.wait_for(websocket.receive_text(), timeout=60)
    except (WebSocketDisconnect, asyncio.TimeoutError, Exception):
        ws_manager.disconnect(websocket)


# =================== MODBUS / OPC-UA CONNECTORS ===================
async def _poll_modbus_device(device: dict, tags: List[dict]):
    try:
        from pymodbus.client import AsyncModbusTcpClient
    except Exception as e:
        log.warning(f"pymodbus missing: {e}")
        return
    host = device.get("host") or ""
    port = int(device.get("port") or 502)
    unit = int(device.get("unit_id") or 1)
    if not host:
        return
    client = AsyncModbusTcpClient(host, port=port)
    try:
        ok = await client.connect()
        if not ok:
            await db.devices.update_one({"id": device["id"]}, {"$set": {"status": "offline"}})
            return
        await db.devices.update_one({"id": device["id"]}, {"$set": {"status": "online"}})
        for tag in tags:
            addr = tag.get("register_address")
            if addr is None:
                continue
            rtype = tag.get("register_type", "holding")
            count = int(tag.get("register_count") or 1)
            try:
                if rtype == "holding":
                    rr = await client.read_holding_registers(addr, count=count, slave=unit)
                elif rtype == "input":
                    rr = await client.read_input_registers(addr, count=count, slave=unit)
                elif rtype == "coil":
                    rr = await client.read_coils(addr, count=count, slave=unit)
                else:
                    rr = await client.read_discrete_inputs(addr, count=count, slave=unit)
                if rr.isError():
                    continue
                regs = rr.registers if hasattr(rr, "registers") else rr.bits
                raw = float(regs[0]) if regs else 0.0
                await _apply_reading(tag, raw, now_utc())
            except Exception as e:
                log.debug(f"modbus read {tag['name']}: {e}")
    except Exception as e:
        log.warning(f"modbus device {device['name']}: {e}")
        await db.devices.update_one({"id": device["id"]}, {"$set": {"status": "offline"}})
    finally:
        try: client.close()
        except Exception: pass


async def _poll_opcua_device(device: dict, tags: List[dict]):
    try:
        from asyncua import Client as OpcUaClient
    except Exception:
        return
    url = device.get("opcua_url") or ""
    if not url:
        return
    try:
        async with OpcUaClient(url=url, timeout=5) as client:
            await db.devices.update_one({"id": device["id"]}, {"$set": {"status": "online"}})
            for tag in tags:
                nid = tag.get("opcua_node_id")
                if not nid:
                    continue
                try:
                    node = client.get_node(nid)
                    val = await node.read_value()
                    raw = float(val)
                    await _apply_reading(tag, raw, now_utc())
                except Exception as e:
                    log.debug(f"opcua read {tag['name']}: {e}")
    except Exception as e:
        log.warning(f"opcua device {device['name']}: {e}")
        await db.devices.update_one({"id": device["id"]}, {"$set": {"status": "offline"}})


async def connector_loop():
    while True:
        try:
            devices = await db.devices.find({"connector": {"$in": ["modbus_tcp", "opcua"]}}, {"_id": 0}).to_list(500)
            for dev in devices:
                tags = await db.tags.find({"device_id": dev["id"]}, {"_id": 0}).to_list(500)
                if dev.get("connector") == "modbus_tcp":
                    asyncio.create_task(_poll_modbus_device(dev, tags))
                elif dev.get("connector") == "opcua":
                    asyncio.create_task(_poll_opcua_device(dev, tags))
        except Exception as e:
            log.exception(f"connector loop: {e}")
        # min interval across devices
        intervals = [int(d.get("poll_interval_ms") or 1000) for d in (devices or [])]
        await asyncio.sleep(max(0.2, (min(intervals) if intervals else 1000) / 1000.0))


@api.get("/")
async def root():
    return {"service": "SCADA Backend", "status": "running"}


# =================== INGEST (GATEWAY) ===================
async def _evaluate_status(tag: dict, eng_val: float) -> str:
    if tag.get("tag_type") == "digital":
        return "normal"
    cl, ch = tag.get("critical_low"), tag.get("critical_high")
    wl, wh = tag.get("warning_low"), tag.get("warning_high")
    if (cl is not None and eng_val < cl) or (ch is not None and eng_val > ch):
        return "critical"
    if (wl is not None and eng_val < wl) or (wh is not None and eng_val > wh):
        return "warning"
    return "normal"


async def _apply_reading(tag: dict, raw_value: float, ts: datetime) -> dict:
    scale = float(tag.get("scale") or 1.0)
    offset = float(tag.get("offset") or 0.0)
    eng_val = round(raw_value * scale + offset, 4)
    status = await _evaluate_status(tag, eng_val)
    await db.tags.update_one({"id": tag["id"]}, {"$set": {
        "current_value": eng_val, "current_status": status, "last_update": ts.isoformat()
    }})
    await db.readings.insert_one({
        "tag_id": tag["id"], "site_id": tag["site_id"],
        "value": eng_val, "status": status, "ts": ts.isoformat()
    })
    await ws_manager.broadcast({
        "type": "tag_update", "tag_id": tag["id"], "site_id": tag["site_id"],
        "value": eng_val, "status": status, "ts": ts.isoformat(), "name": tag["name"]
    })
    if status in ("warning", "critical"):
        recent = await db.alarms.find_one({"tag_id": tag["id"], "active": True})
        if not recent:
            await db.alarms.insert_one({
                "id": str(uuid.uuid4()),
                "tag_id": tag["id"], "tag_name": tag["name"], "site_id": tag["site_id"],
                "severity": status, "value": eng_val, "unit": tag.get("unit", ""),
                "message": f"{tag['name']} = {eng_val}{tag.get('unit','')} ({status.upper()})",
                "ts": ts.isoformat(), "active": True, "acknowledged": False,
                "ack_by": None, "ack_at": None,
            })
    else:
        await db.alarms.update_many(
            {"tag_id": tag["id"], "active": True},
            {"$set": {"active": False, "cleared_at": ts.isoformat()}}
        )
    return {"tag_id": tag["id"], "value": eng_val, "status": status}


@api.post("/log")
@api.post("/ingest")
@api.post("/ingest/{key}")
async def ingest(request: Request, key: Optional[str] = None,
                  api_key: Optional[str] = Query(None)):
    """Gateway ingestion endpoint. Public — no auth required.
    Just POST your JSON payload here.
    Payload examples:
      Single: {"DeviceID":"1","P1":"1305","P2":"2004",...}
      Batch:  {"readings":[{"DeviceID":"1","P1":"1305",...}, ...]}
    Optional timestamp: use "timestamp" (ISO) or "DT"/"Date"/"ts" (Unix seconds/ms).
    """
    import json as _json
    raw_body = await request.body()
    raw_text = raw_body.decode("utf-8", errors="replace") if raw_body else ""
    content_type = request.headers.get("content-type", "")
    client_ip = request.client.host if request.client else ""

    payload: Dict[str, Any] = {}
    parse_error: Optional[str] = None
    if raw_text.strip():
        try:
            payload = _json.loads(raw_text)
        except Exception:
            cleaned = raw_text.strip().lstrip("\ufeff")
            try:
                payload = _json.loads(cleaned)
            except Exception:
                if "form" in content_type or "=" in raw_text:
                    try:
                        from urllib.parse import parse_qs
                        parsed = parse_qs(raw_text)
                        payload = {k: v[0] if v else "" for k, v in parsed.items()}
                    except Exception as e:
                        parse_error = f"cannot parse body: {e}"
                else:
                    parse_error = "invalid JSON body"

    async def _log_activity(status: int, note: str, accepted: int = 0, err_count: int = 0):
        try:
            await db.ingest_log.insert_one({
                "id": str(uuid.uuid4()),
                "ts": now_utc().isoformat(),
                "ip": client_ip,
                "content_type": content_type,
                "status": status,
                "note": note,
                "accepted": accepted,
                "errors": err_count,
                "raw_body": raw_text[:2000],
            })
            count = await db.ingest_log.count_documents({})
            if count > 500:
                oldest = await db.ingest_log.find({}, {"_id": 1}).sort("ts", 1).to_list(count - 500)
                if oldest:
                    await db.ingest_log.delete_many({"_id": {"$in": [d["_id"] for d in oldest]}})
        except Exception:
            pass

    if parse_error:
        await _log_activity(400, parse_error)
        raise HTTPException(status_code=400, detail=parse_error)

    # Normalize records: allow readings as list, as dict (single-wrapped), or bare object
    if isinstance(payload.get("readings"), list):
        records = payload["readings"]
    elif isinstance(payload.get("readings"), dict):
        records = [payload["readings"]]
    else:
        records = [payload]
    results = []
    errors = []
    for rec in records:
        if not isinstance(rec, dict):
            errors.append({"record": str(rec)[:80], "error": "not a JSON object"})
            continue
        device_ext = str(rec.get("DeviceID") or rec.get("deviceId") or rec.get("device_id") or rec.get("DeviceId") or "").strip()
        if not device_ext:
            errors.append({"record": {k: v for k, v in rec.items() if k not in ("api_key","ApiKey","apiKey")}, "error": "missing DeviceID"})
            continue
        device = await db.devices.find_one({"external_id": device_ext}, {"_id": 0})
        if not device:
            errors.append({"DeviceID": device_ext, "error": "device not registered"})
            continue
        await db.devices.update_one({"id": device["id"]}, {"$set": {"status": "online"}})

        ts_raw = rec.get("timestamp") or rec.get("DT") or rec.get("Date") or rec.get("ts")
        ts = now_utc()
        if ts_raw:
            parsed_ok = False
            try:
                if isinstance(ts_raw, (int, float)):
                    n = float(ts_raw)
                    if n > 1e12: n = n / 1000.0
                    ts = datetime.fromtimestamp(n, tz=timezone.utc); parsed_ok = True
                elif isinstance(ts_raw, str) and ts_raw.strip().lstrip("-").isdigit():
                    n = float(ts_raw)
                    if n > 1e12: n = n / 1000.0
                    ts = datetime.fromtimestamp(n, tz=timezone.utc); parsed_ok = True
                else:
                    ts = datetime.fromisoformat(str(ts_raw).replace("Z", "+00:00"))
                    if ts.tzinfo is None: ts = ts.replace(tzinfo=timezone.utc)
                    parsed_ok = True
            except Exception:
                pass
            if not parsed_ok:
                # Try common gateway date formats
                for fmt in ("%d/%m/%Y %H:%M:%S", "%m/%d/%Y %H:%M:%S",
                            "%Y-%m-%d %H:%M:%S", "%d-%m-%Y %H:%M:%S",
                            "%Y/%m/%d %H:%M:%S", "%d/%m/%Y %H:%M",
                            "%d %b %Y %H:%M:%S", "%d %B %Y %H:%M:%S"):
                    try:
                        ts = datetime.strptime(str(ts_raw).strip(), fmt).replace(tzinfo=timezone.utc)
                        parsed_ok = True
                        break
                    except Exception:
                        continue
            if not parsed_ok:
                ts = now_utc()

        tags = await db.tags.find({"device_id": device["id"]}, {"_id": 0}).to_list(500)
        by_param = {t.get("param_name"): t for t in tags if t.get("param_name")}

        SKIP_KEYS = {"DeviceID", "deviceId", "device_id", "DeviceId",
                     "timestamp", "DT", "Date", "ts",
                     "api_key", "ApiKey", "apiKey"}
        for pkey, raw in rec.items():
            if pkey in SKIP_KEYS:
                continue
            tag = by_param.get(pkey)
            if not tag:
                errors.append({"DeviceID": device_ext, "param": pkey, "error": "no tag mapped"})
                continue
            try:
                raw_val = float(raw)
            except (TypeError, ValueError):
                errors.append({"param": pkey, "error": f"non-numeric: {raw}"})
                continue
            r = await _apply_reading(tag, raw_val, ts)
            results.append(r)

    await _log_activity(200, "ok", accepted=len(results), err_count=len(errors))
    return {"accepted": len(results), "errors": errors, "results": results}


@api.get("/ingest/log")
async def ingest_log_list(limit: int = 50, user: dict = Depends(require_admin)):
    logs = await db.ingest_log.find({}, {"_id": 0}).sort("ts", -1).to_list(min(limit, 500))
    return logs


# =================== SETTINGS ===================
@api.get("/settings")
async def settings_get(user: dict = Depends(require_admin)):
    s = await get_settings()
    return {**s, "ingest_api_key_set": bool(os.environ.get("INGEST_API_KEY"))}


@api.put("/settings")
async def settings_put(body: SettingsIn, user: dict = Depends(require_admin)):
    update = {k: v for k, v in body.model_dump().items() if v is not None}
    if update:
        await db.settings.update_one({"id": "global"}, {"$set": update}, upsert=True)
    return await get_settings()


@api.get("/ingest/info")
async def ingest_info(user: dict = Depends(require_admin)):
    """Return helpful info for configuring the gateway."""
    devices = await db.devices.find({}, {"_id": 0}).to_list(500)
    return {
        "endpoint": "/api/log",
        "method": "POST",
        "auth_required": False,
        "example_payload": {"DeviceID": "1", "P1": "1305", "P2": "2004", "P3": "1840"},
        "devices": [{"id": d["id"], "name": d["name"], "external_id": d.get("external_id", "")} for d in devices],
    }


# =================== APP SETUP ===================
app.include_router(api)
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("shutdown")
async def shutdown():
    mongo_client.close()
