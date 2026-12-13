"""Bounded retention and atomic PostgreSQL archives. No user input is executed."""

import asyncio
import os
from pathlib import Path

from app.core.policy import policy
from app.database.db import engine, now, run, scalar


async def invoke(*args, env):
    proc = await asyncio.create_subprocess_exec(
        *args,
        env=env,
        stderr=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.DEVNULL,
    )
    try:
        if await asyncio.wait_for(proc.wait(), 7200):
            raise RuntimeError("PostgreSQL archive operation failed")
    finally:
        if proc.returncode is None:
            proc.terminate()
            await proc.wait()


async def backup(copies=7):
    folder = Path(os.environ["BACKUP_DIR"])
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    url = engine.url
    env = {
        k: v
        for k, v in os.environ.items()
        if k.startswith("PG") or k in ("PATH", "LANG", "TZ")
    }
    env.update(
        PGHOST=url.host,
        PGPORT=str(url.port or 5432),
        PGDATABASE=url.database,
        PGUSER=url.username,
        PGPASSWORD=url.password or "",
    )
    target = folder / now().strftime("st-scada-%Y%m%dT%H%M%S%fZ.dump")
    part = target.with_suffix(".partial")
    try:
        part.touch(mode=0o600, exist_ok=False)
        await invoke(
            "pg_dump",
            "--format=custom",
            "--no-owner",
            "--no-privileges",
            "--no-password",
            "--file",
            str(part),
            env=env,
        )
        await invoke("pg_restore", "--file=/dev/null", str(part), env=env)
        part.replace(target)
        async with engine.begin() as c:
            await run(c, "update system_settings set last_backup=now()")
            await run(
                c,
                "insert into audit_log(actor,action,resource) values('Maintenance','verify backup',:n)",
                n=target.name,
            )
        for old in sorted(
            folder.glob("st-scada-????????T????????????Z.dump"), reverse=True
        )[copies:]:
            old.unlink()
        return target
    except Exception:
        async with engine.begin() as c:
            await run(
                c,
                "insert into audit_log(actor,action,resource,result) values('Maintenance','backup','PostgreSQL','failed')",
            )
        raise
    finally:
        part.unlink(missing_ok=True)


async def maintain():
    async with engine.begin() as c:
        rule = await policy(c)
        due = rule.backup_hours and await scalar(
            c,
            "select last_backup is null or last_backup<now()-:h*interval '1 hour' from system_settings",
            h=rule.backup_hours,
        )
        await run(c, "delete from sessions where expires<=now()")
        await run(c, "delete from login_attempts where started<now()-interval '2 days'")
        await run(
            c,
            "update users set mfa_pending=null,mfa_pending_until=null where mfa_pending_until<now()",
        )
    if due:
        await backup(rule.backup_copies)
    for table, days, condition in (
        ("ingest_log", rule.ingestion_days, "ts"),
        ("alarms", rule.alarm_days, "not active and cleared_at"),
        ("readings", rule.history_days, "ts"),
    ):
        if days:
            async with engine.begin() as c:
                result = await run(
                    c,
                    f"""delete from {table} where (tableoid,ctid) in
                  (select tableoid,ctid from {table} where {condition}<now()-:days*interval '1 day' limit 10000)""",
                    days=days,
                )
                if result.rowcount:
                    await run(
                        c,
                        "insert into audit_log(actor,action,resource) values('Maintenance','retention',:r)",
                        r=f"{table} {result.rowcount}",
                    )


if __name__ == "__main__":
    asyncio.run(backup())
