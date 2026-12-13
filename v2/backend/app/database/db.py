import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

load_dotenv(Path(__file__).resolve().parents[3] / ".env")
engine = create_async_engine(
    os.environ["DATABASE_URL"].replace("postgresql://", "postgresql+asyncpg://", 1),
    pool_pre_ping=True,
    pool_size=int(os.getenv("DB_POOL_SIZE", "12")),
    max_overflow=int(os.getenv("DB_OVERFLOW", "8")),
    pool_recycle=1800,
    hide_parameters=True,
    connect_args={"server_settings": {"timezone": "UTC"}},
)


def uid():
    return str(uuid.uuid4())


def now():
    return datetime.now(timezone.utc)


def js(x):
    return json.dumps(
        x,
        default=lambda obj: obj.isoformat() if isinstance(obj, datetime) else str(obj),
        allow_nan=False,
    )


async def db():
    async with engine.begin() as c:
        yield c


async def run(c, q, **p):
    return await c.execute(text(q), p)


async def rows(c, q, **p):
    return [dict(x) for x in (await run(c, q, **p)).mappings()]


async def one(c, q, **p):
    r = (await run(c, q, **p)).mappings().first()
    return dict(r) if r else None


async def scalar(c, q, **p):
    return (await run(c, q, **p)).scalar()
