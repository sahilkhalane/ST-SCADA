"""Time a warm authenticated trend query against 86,400 synthetic seconds."""

from app.database.db import engine, run, now, scalar
from app.main import app
import os, asyncio, httpx, time, statistics, math
from datetime import timedelta


async def main():
    assert engine.url.database == "scada_benchmark"
    end = now()
    async with engine.begin() as c:
        if not await scalar(c, "select count(*) from readings where tag_id='tag0'"):
            await run(
                c,
                """insert into readings(site_id,tag_id,ts,value,status)
   select 'load','tag0',cast(:ts as timestamptz)-i*interval '1 second',sin(i),'normal' from generate_series(0,86399) i""",
                ts=end,
            )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app), base_url="http://localhost"
    ) as client:
        login = await client.post(
            "/api/auth/login",
            json=dict(email="test@example.com", password=os.environ["ADMIN_PASSWORD"]),
        )
        login.raise_for_status()
        times = []
        for _ in range(11):
            start = time.perf_counter()
            response = await client.get(
                "/api/tags/tag0/history",
                params=dict(
                    start=(end - timedelta(days=1)).isoformat(),
                    end=end.isoformat(),
                    points=650,
                ),
            )
            response.raise_for_status()
            times.append((time.perf_counter() - start) * 1000)
            result = response.json()
        print(
            "ms",
            times,
            "median",
            statistics.median(times[1:]),
            "warm nearest-rank p95",
            max(times[1:]),
            "stats",
            result["stats"],
            "returned",
            len(result["readings"]),
        )
    await engine.dispose()


asyncio.run(main())
