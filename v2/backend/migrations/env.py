import asyncio

from alembic import context

from app.database.db import engine


def run(conn):
    context.configure(connection=conn)
    with context.begin_transaction():
        context.run_migrations()


async def migrate():
    async with engine.connect() as c:
        await c.run_sync(run)
    await engine.dispose()


asyncio.run(migrate())
