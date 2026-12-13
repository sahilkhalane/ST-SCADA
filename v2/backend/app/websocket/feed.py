import asyncio
import time

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.core.access import LIVE, can
from app.core.security import lookup, origin, root, signal_scope, token
from app.database.db import engine, js, now, one, rows

router = APIRouter()


async def values(c, s):
    return await rows(
        c,
        """select t.id,t.device_id,l.ts,l.value,l.status,l.source,
 case when l.ts is null then 'offline' when l.quality!='good' then l.quality when l.ts>now()+interval '5 minutes' then 'bad'
 when now()-l.ts > greatest((select coalesce((policy->>'freshness_seconds')::int,6) from system_settings),(d.config->>'poll_interval_ms')::float8*.004)*interval '1 second' then 'stale'
 else 'good' end quality from tags t join devices d on d.id=t.device_id left join latest l on l.tag_id=t.id where t.site_id=:s""",
        s=s,
    )


async def summary(c, s, data):
    from collections import Counter

    count = Counter(x["status"] for x in data if x["quality"] == "good")
    return dict(
        tag_count=len(data),
        devices_online=len({x["device_id"] for x in data if x["quality"] == "good"}),
        **{
            level + "_tags": count[level] for level in ("normal", "critical", "warning")
        },
        **await one(
            c,
            """select count(*) active_alarms,count(*) filter(where severity='critical') critical_alarms,count(*) filter(where severity='warning') warning_alarms,(select count(*) from devices where site_id=:s) device_count from alarms where site_id=:s and active""",
            s=s,
        ),
    )


class Feed:
    def __init__(self):
        self.lock = asyncio.Lock()
        self.stamp = 0
        self.users = 0

    async def snapshot(self, c, s, rev):
        async with self.lock:
            if (
                time.monotonic() - self.stamp > 0.95
                or getattr(self, "rev", None) != rev
            ):
                self.data = await values(c, s)
                self.meta = await summary(c, s, self.data)
                self.stamp = time.monotonic()
                self.rev = rev
            return self.data, self.meta


feeds = {}


@router.websocket("/ws")
async def ws(websocket: WebSocket, site_id: str, ids: str = ""):
    if not origin(websocket):
        return await websocket.close(code=4403)
    allowed = set(ids.split(",")) if ids else None
    feed = feeds.setdefault(site_id, Feed())
    feed.users += 1
    previous = {}
    seq = 0
    sent = 0
    meta = None
    try:
        while True:
            async with engine.begin() as c:
                u = await lookup(c, token(websocket))
                if (
                    not u
                    or not can(u, *LIVE)
                    or not (root(u) or site_id in u["site_ids"])
                ):
                    return await websocket.close(code=4403)
                r = await one(
                    c,
                    "select rev,scenario,simulator_enabled from sites join settings on id=site_id where id=:s",
                    s=site_id,
                )
                if not r:
                    return await websocket.close(code=4404)
                if not seq and websocket.application_state.name == "CONNECTING":
                    await websocket.accept()
                data, stats = await feed.snapshot(c, site_id, r["rev"])
                permitted = await signal_scope(c, u, site_id)
                if permitted is not None:
                    data = [x for x in data if x["id"] in permitted]
                    stats = {
                        "tag_count": len(data),
                        "device_count": len({x["device_id"] for x in data}),
                        "devices_online": len(
                            {x["device_id"] for x in data if x["quality"] == "good"}
                        ),
                    }
            if not can(u, "alarms.view"):
                stats = {k: v for k, v in stats.items() if "alarm" not in k}
            current = {
                x["id"]: x for x in data if allowed is None or x["id"] in allowed
            }
            changes = [x for i, x in current.items() if previous.get(i) != x]
            removed = list(previous.keys() - current.keys())
            new_meta = {**stats, **r}
            if (
                changes
                or removed
                or not seq
                or meta != new_meta
                or time.monotonic() - sent >= 4
            ):
                seq += 1
                sent = time.monotonic()
                await asyncio.wait_for(
                    websocket.send_text(
                        js(
                            dict(
                                type="snapshot"
                                if seq == 1
                                else "delta"
                                if changes or removed or meta != new_meta
                                else "heartbeat",
                                seq=seq,
                                ts=now(),
                                values=changes,
                                removed=removed,
                                summary=new_meta,
                            )
                        )
                    ),
                    4,
                )
                previous = current
                meta = new_meta
            try:
                msg = await asyncio.wait_for(websocket.receive_text(), 0.12)
                if msg == "snapshot":
                    seq = 0
                    previous = {}
                else:
                    await asyncio.sleep(0.2)
            except TimeoutError:
                pass
    except (TimeoutError, WebSocketDisconnect, RuntimeError):
        pass
    finally:
        feed.users -= 1
        if not feed.users:
            feeds.pop(site_id, None)
