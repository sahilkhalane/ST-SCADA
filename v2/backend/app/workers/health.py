"""Docker health probe scoped to the configured database."""

import asyncio
from app.database.db import engine, scalar


async def healthy():
    async with engine.begin() as c:
        result = await scalar(
            c,
            "select exists(select 1 from pg_locks where locktype='advisory' and objid=479205 and database=(select oid from pg_database where datname=current_database()) and granted)",
        )
    await engine.dispose()
    return result


if __name__ == "__main__":
    raise SystemExit(0 if asyncio.run(healthy()) else 1)
