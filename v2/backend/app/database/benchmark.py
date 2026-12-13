"""Prepare an isolated test database only."""

import asyncio
import os

from sqlalchemy import text

from app.core.security import password
from app.database.db import engine, js, run
from app.repositories.config import site, store
from app.schemas.inputs import Device, Site, Tag


async def main():
    assert engine.url.database in {
        "scada_benchmark",
        "scada_sustained",
    } and engine.url.host in {"localhost", "127.0.0.1"}
    async with engine.begin() as c:
        await run(
            c,
            "insert into users(id,name,email,role,password_hash) values('test','Test','test@example.com','super_admin',:h)",
            h=await password(os.environ["ADMIN_PASSWORD"]),
        )
        await site(c, Site(name="Benchmark", customer="Test"), "load")
        await store(c, Device(site_id="load", name="Bench"), "bench")
        await c.execute(
            text(
                "insert into tags(id,site_id,device_id,name,config) values(:id,'load','bench',:id,:config)"
            ),
            [
                dict(
                    id=f"tag{i}",
                    config=js(
                        Tag(
                            site_id="load", device_id="bench", name=f"tag{i}"
                        ).model_dump(
                            exclude={"site_id", "device_id", "name", "param_name"}
                        )
                    ),
                )
                for i in range(1000)
            ],
        )
        await run(c, "update settings set simulator_enabled=true")
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
