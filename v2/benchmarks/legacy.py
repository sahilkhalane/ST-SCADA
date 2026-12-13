"""Run with original backend on PYTHONPATH, using only a disposable loopback database."""

import asyncio, time, os, secrets, statistics

os.environ.update(
    MONGO_URL="mongodb://127.0.0.1:57017",
    DB_NAME="synthetic_" + secrets.token_hex(5),
    JWT_SECRET=secrets.token_hex(32),
    ADMIN_PASSWORD=secrets.token_hex(24),
)
import server


async def main():
    s = server
    await s.db.settings.insert_one(dict(id="global", simulator_enabled=False))
    await s.startup()
    for task in asyncio.all_tasks():
        if task != asyncio.current_task() and task.get_coro().__name__ in (
            "simulator_loop",
            "connector_loop",
        ):
            task.cancel()
    model = await s.db.tags.find_one({"param_name": "P1"}, {"_id": 0})
    await s.db.tags.insert_many(
        [
            {
                **model,
                "id": str(i),
                "param_name": f"P{i + 11}",
                "warning_low": None,
                "warning_high": None,
                "critical_low": None,
                "critical_high": None,
            }
            for i in range(990)
        ]
    )
    await s.db.settings.update_one({}, {"$set": {"simulator_enabled": True}})
    job = asyncio.create_task(s.simulator_loop())
    while await s.db.readings.count_documents({}) < 5000:
        await asyncio.sleep(0.1)
    job.cancel()
    times = sorted(await s.db.readings.distinct("ts"))
    print(
        "1000 tags, nominal 2s, intervals",
        [
            (s.datetime.fromisoformat(b) - s.datetime.fromisoformat(a)).total_seconds()
            for a, b in zip(times, times[1:])
        ],
    )
    print("readings", await s.db.readings.count_documents({}))
    print("db", s.DB_NAME)
    await s.shutdown()


asyncio.run(main())
