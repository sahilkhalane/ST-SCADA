import asyncio
import json
import logging
import math
import random
import signal
import time

from app.connectors.readonly import poll
from app.core.policy import demo, validate_environment
from app.database.db import engine, now, rows, scalar
from app.repositories.config import configs
from app.services.readings import record, sample
from app.workers.maintenance import maintain


def simulate(t, stamp, scenario):
    tick = stamp.timestamp()
    lo = t["min_value"]
    hi = t["max_value"]
    span = hi - lo
    wave = (
        math.sin(tick / 11 + sum(map(ord, t["id"])))
        + 0.32 * math.sin(tick / 3)
        + random.uniform(-0.18, 0.18)
    )
    value = lo + span * (0.5 + 0.24 * wave)
    if t["sim_pattern"] == "walk":
        value = min(
            hi,
            max(
                lo,
                (t.get("current_value") or lo + span * 0.5)
                + random.uniform(-0.02, 0.02) * span,
            ),
        )
    if t["sim_pattern"] == "random":
        value = random.uniform(lo, hi)
    if t["tag_type"] == "digital" or t["sim_pattern"] == "bool":
        value = float(random.random() < 0.95)
    if "demo_value" in t:
        value = t["demo_value"] + wave * t.get("swing", 0)
        if t["id"] == "pressure" and scenario in ("warning", "critical", "mixed"):
            value = (12.85 if scenario == "warning" else 14.25) + wave * 0.09
        if t["id"] == "return-temp" and scenario in ("warning", "mixed"):
            value = 94 + wave * 0.5
    if scenario == "lost" or (scenario == "offline" and t["external_id"] == "1"):
        return sample(
            t, None, stamp, "simulation", "lost" if scenario == "lost" else "offline"
        )
    return sample(t, round(value, 4), stamp, "simulation")


async def cycle(s, mode, stamp):
    async with engine.begin() as c:
        tags = await configs(c, "tags", s)
        await record(
            c, s, [simulate(t, stamp, mode) for t in tags], {t["id"]: t for t in tags}
        )


async def acquire(d):
    async with engine.begin() as c:
        tags = await configs(c, "tags", d["site_id"], device=d["id"])
    data = await poll(d, tags)
    async with engine.begin() as c:
        if not await scalar(
            c, "select simulator_enabled from settings where site_id=:s", s=d["site_id"]
        ):
            await record(c, d["site_id"], data, {t["id"]: t for t in tags})


async def safe(job):
    try:
        await job
    except Exception as error:
        logging.error(
            json.dumps({"event": "acquisition failure", "error": type(error).__name__})
        )


async def worker(stop):
    async with engine.connect() as leader:
        if not await scalar(leader, "select pg_try_advisory_lock(479205)"):
            raise SystemExit("Acquisition already running")
        await leader.commit()
        due = {}
        jobs = {}
        refresh = 0
        while not stop.is_set():
            clock = time.monotonic()
            if clock >= refresh:
                sites = await rows(leader, "select * from settings")
                devices = await configs(leader, "devices")
                await leader.commit()
                refresh = clock + 1
            simulated = {
                s["site_id"]: s["scenario"]
                for s in sites
                if demo() and s["simulator_enabled"]
            }
            work = [
                ("site" + s, 1, lambda s=s, m=m: cycle(s, m, now()))
                for s, m in simulated.items()
            ]
            work.extend(
                (
                    "device" + d["id"],
                    d["poll_interval_ms"] / 1000,
                    lambda d=d: acquire(d),
                )
                for d in devices
                if d["site_id"] not in simulated and d["connector"] != "none"
            )
            work.append(("maintenance", 60, maintain))
            jobs = {k: v for k, v in jobs.items() if not v.done()}
            for k, interval, job in work:
                if clock >= due.get(k, 0) and (k not in jobs or jobs[k].done()):
                    due[k] = max(due.get(k, clock) + interval, clock + interval * 0.5)
                    jobs[k] = asyncio.create_task(safe(job()))
            await asyncio.sleep(0.04)

        if jobs:
            _, pending = await asyncio.wait(jobs.values(), timeout=15)
            for task in pending:
                task.cancel()
            await asyncio.gather(*jobs.values(), return_exceptions=True)
        await scalar(leader, "select pg_advisory_unlock(479205)")


async def main():
    validate_environment()
    stop = asyncio.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        asyncio.get_running_loop().add_signal_handler(sig, stop.set)
    while not stop.is_set():
        try:
            await worker(stop)
        except Exception as exc:
            logging.error(
                json.dumps({"event": "worker reconnect", "error": type(exc).__name__})
            )
            await asyncio.sleep(3)
        finally:
            await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
