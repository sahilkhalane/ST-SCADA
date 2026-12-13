from app.database.db import rows, run, uid


def status(t, v):
    if t["tag_type"] != "digital":
        for level in ("critical", "warning"):
            lo, hi = t.get(level + "_low"), t.get(level + "_high")
            if (lo is not None and v < lo) or (hi is not None and v > hi):
                return level
    return "normal"


async def reconcile(c, s, samples, tags):
    active = {
        a["tag_id"]: a
        for a in await rows(
            c,
            "select id,tag_id,severity from alarms where site_id=:s and active for update",
            s=s,
        )
    }
    for x in samples:
        if x["quality"] != "good":
            continue
        i = x["tag_id"]
        t = tags[i]
        level = x["status"]
        a = active.get(i)
        p = dict(
            i=i,
            s=s,
            n=t["name"],
            e=t["equipment"],
            unit=t["unit"],
            v=x["value"],
            ts=x["ts"],
            level=level,
            m=f"{t['name']} = {x['value']} {t['unit']} ({level.upper()})",
        )
        if a and level == "normal":
            await run(
                c,
                "update alarms set active=false,cleared_at=:ts where id=:aid",
                aid=a["id"],
                **p,
            )
            del active[i]
        elif a and level == "critical" and a["severity"] == "warning":
            await run(
                c,
                "update alarms set severity='critical',escalated_at=:ts,escalated_value=:v,message=:m where id=:aid",
                aid=a["id"],
                **p,
            )
            a["severity"] = level
        elif not a and level != "normal":
            aid = uid()
            await run(
                c,
                "insert into alarms(id,site_id,tag_id,tag_name,equipment,unit,ts,value,severity,message) values(:aid,:s,:i,:n,:e,:unit,:ts,:v,:level,:m)",
                aid=aid,
                **p,
            )
            active[i] = dict(id=aid, severity=level)
