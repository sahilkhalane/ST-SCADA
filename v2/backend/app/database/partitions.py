import asyncio

from app.database.db import engine, now, run


async def create(c, start, months):
    for i in range(months):
        y, m = divmod(start.year * 12 + start.month - 1 + i, 12)
        a = f"{y}-{m + 1:02d}-01"
        b = f"{y + (m == 11)}-{(m + 1) % 12 + 1:02d}-01"
        await run(
            c,
            f"create table if not exists readings_{y}_{m + 1:02d} partition of readings for values from ('{a}') to ('{b}')",
        )


async def main():
    async with engine.begin() as c:
        await create(c, now().replace(month=1), 24)
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
