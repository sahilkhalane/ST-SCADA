import time
from collections import defaultdict, deque

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from app.api import accounts, configuration, history, ingestion, mimics
from app.core.access import require
from app.core.security import auth, origin, scope
from app.database.db import db, scalar
from app.websocket import feed

app = FastAPI(
    title="ST-SCADA",
    version="2.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    redoc_url=None,
)
limits = defaultdict(deque)


@app.middleware("http")
async def guard(req: Request, call_next):
    path = req.url.path
    if req.method not in ("GET", "HEAD") and not origin(req):
        return JSONResponse({"detail": "Invalid origin"}, 403)
    key = (req.client.host if req.client else "-", path == "/api/auth/login")
    q = limits[key]
    t = time.monotonic()
    while q and q[0] < t - 60:
        q.popleft()
    if len(q) >= (30 if key[1] else 5000):
        return JSONResponse({"detail": "Rate limit"}, 429)
    q.append(t)
    if int(req.headers.get("content-length", 0)) > 6500000:
        return JSONResponse({"detail": "Payload too large"}, 413)
    res = await call_next(req)
    res.headers["X-Content-Type-Options"] = "nosniff"
    res.headers["Cache-Control"] = res.headers.get("Cache-Control", "no-store")
    return res


@app.exception_handler(IntegrityError)
async def conflict(req, exc):
    return JSONResponse(
        {"detail": "Duplicate ID or mapping, or invalid reference"}, 409
    )


@app.exception_handler(RequestValidationError)
async def invalid(req, exc):
    return JSONResponse(
        {
            "detail": ", ".join(
                str(e["loc"][-1]) + " – " + e["msg"] for e in exc.errors()
            )
        },
        422,
    )


@app.get("/api/health")
@app.get("/api/")
async def health(c=Depends(db)):
    return {
        "service": "ST-SCADA",
        "database": await scalar(c, "select 1"),
        "worker": await scalar(
            c,
            "select exists(select 1 from pg_locks where locktype='advisory' and objid=479205 and granted)",
        ),
    }


@app.get("/api/dashboard/summary")
async def stats(site_id: str, c=Depends(db), u=Depends(auth)):
    require(u, "dashboard.view")
    scope(u, site_id)
    return await feed.summary(c, site_id, await feed.values(c, site_id))


for module in (accounts, configuration, ingestion, mimics, history, feed):
    app.include_router(module.router, prefix="/api")
