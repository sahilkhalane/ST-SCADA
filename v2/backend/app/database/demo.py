"""Editable initial document. Every instrument references a persisted simulated tag."""

import asyncio
import os

from app.api.mimics import Diagram, persist
from app.core.policy import demo, validate_environment
from app.core.security import password
from app.database.db import engine, js, run, scalar, uid
from app.repositories.config import site, store
from app.schemas.inputs import Device, Site, Tag

TAGS = [
    ("pressure", "Steam pressure", "bar", 0, 16, 10.4, 0.38, 1, 1, 12, 14),
    ("steam-flow", "Steam flow", "t/h", 0, 25, 18.6, 0.95, 1, 2),
    ("steam-temp", "Steam temperature", "°C", 0, 300, 214, 3.4, 1, 1),
    ("feed-level", "Feedwater level", "%", 0, 100, 72, 3, 2, 1),
    ("return-temp", "Condensate temperature", "°C", 0, 120, 79, 0.5, 4, 1, 90, 100),
    ("drum-level", "Drum level", "%", 0, 100, 62, 2.3, 1, 1),
    ("feed-temp", "Feedwater temperature", "°C", 0, 130, 85, 1.25, 2, 1),
    ("feed-flow", "Feedwater flow", "m³/h", 0, 32, 20.5, 0.8, 2, 1),
    ("pump-a", "P-101A running", "", 0, 1, 1, 0, 2, 0),
    ("pump-b", "P-101B running", "", 0, 1, 0, 0, 2, 0),
    ("load-a", "Process A flow", "t/h", 0, 12, 7.2, 0.6, 3, 2),
    ("load-b", "Process B flow", "t/h", 0, 12, 6.1, 0.4, 3, 2),
    ("load-c", "Process C flow", "t/h", 0, 12, 5.3, 0.5, 3, 2),
    ("return-level", "Recovery tank level", "%", 0, 100, 58, 2, 4, 1),
    ("return-flow", "Condensate return", "m³/h", 0, 22, 16.8, 0.78, 4, 1),
    ("burner", "Burner running", "", 0, 1, 1, 0, 1, 0),
    ("valve", "Steam valve position", "%", 0, 100, 82, 2, 3, 1),
    ("motor", "Fan speed", "rpm", 0, 3000, 1840, 54, 1, 0),
    ("temp-in", "Flue gas temperature", "°C", 0, 300, 172, 4, 1, 1),
    ("eff", "Thermal efficiency", "%", 0, 100, 88.8, 0.65, 1, 1),
]


def boiler(s):
    widgets = []
    pipes = []
    water = "#38bdf8"
    steam = "#ffab4c"
    cond = "#32d4ad"

    def add(i, kind, x, y, w, h, tag="", label="", **props):
        widgets.append(
            dict(id=i, kind=kind, x=x, y=y, w=w, h=h, tag_id=tag, label=label, **props)
        )

    def pipe(tag, c, *points, start="", end=""):
        x, y = points[0]
        xx, yy = zip(*points)
        pipes.append(
            dict(
                id="pipe" + str(len(pipes)),
                kind="pipe",
                x=x,
                y=y,
                w=max(8, max(xx) - min(xx)),
                h=max(8, max(yy) - min(yy)),
                points=[(a - x, b - y) for a, b in points],
                color=c,
                tag_id=tag,
                start=start,
                end=end,
            )
        )

    def txt(i, x, y, w, label, tag="", color="", h=25):
        add(i, "readout" if tag else "text", x, y, w, h, tag, label, color=color)

    # Absolute port routes are stored as local nodes; attached ends are adjusted by the renderer.
    pipe("feed-flow", water, (183, 212), (248, 212))
    for n, y in enumerate([127, 290]):
        tag = "pump-b" if n else "pump-a"
        name = "P-101B" if n else "P-101A"
        pipe(tag, water, (248, 212), (248, y), (310, y))
        pipe(tag, water, (390, y), (454, y), (454, 212))
        add("pump" + tag, "Centrifugal pump", 302, y - 44, 96, 88, tag)
        txt("pname" + tag, 264, y - 79, 168, name)
        add("stat" + tag, "state", 290, y + 45, 118, 24, tag)
    pipe("feed-flow", water, (454, 212), (529, 212))
    pipe("steam-flow", steam, (710, 66), (926, 66))
    pipe("steam-flow", steam, (558, 128), (558, 84))
    pipe("steam-flow", steam, (675, 128), (675, 84))
    pipe("return-flow", cond, (1387, 85), (1387, 402), (1030, 402))
    pipe("return-flow", cond, (819, 402), (119, 402), (119, 300))
    add("tank", "Feedwater tank", 37, 111, 164, 218, "feed-level")
    txt("tank-title", 7, 43, 224, "Feedwater tank")
    txt("tank-t", 14, 72, 210, "", "feed-temp", water)
    txt("flow", 201, 196, 101, "", "feed-flow", water, 32)
    add("drum", "Boiler drum", 517, 40, 200, 53, "drum-level")
    txt("drum-title", 508, 7, 218, "Boiler drum")
    add("boiler", "Steam boiler", 500, 105, 234, 208, "burner")
    txt("boiler-title", 490, 320, 254, "Steam boiler")
    add("boiler-state", "state", 557, 350, 120, 24, "burner")
    txt("temp", 728, 25, 188, "", "steam-temp", steam)
    txt("pressure-label", 742, 128, 166, "Pressure")
    txt("pressure-v", 740, 160, 170, "", "pressure", steam, 36)
    add(
        "pressure-curve", "Mini trend chart", 752, 209, 142, 48, "pressure", color=steam
    )
    add("header", "Steam header", 914, 29, 60, 308, "steam-flow")
    txt("header-label", 851, 338, 182, "Steam header")
    for j, y in enumerate([85, 190, 295]):
        tag = "load-" + "abc"[j]
        pipe(tag, steam, (955, y), (1210, y))
        pipe(tag, cond, (1330, y), (1387, y))
        add(
            "valve" + str(j),
            "Control valve",
            1004,
            y - 40,
            57,
            59,
            "valve",
            color=steam,
        )
        txt("consumer-flow" + str(j), 1063, y - 39, 110, "", tag, steam, 26)
        add(
            "consumer" + str(j),
            "Process consumer",
            1180,
            y - 43,
            174,
            86,
            tag,
            "Process " + "ABC"[j],
        )
    add("return", "Condensate tank", 805, 369, 240, 65, "return-level")
    txt("return-title", 1039, 365, 290, "Condensate recovery")
    txt("return-temp", 685, 364, 117, "", "return-temp", cond, 28)
    txt("return-pipe", 248, 365, 330, "Condensate return")
    # Port locations are normalized to the associated machine bounds.
    by_id = {w["id"]: w for w in widgets}
    links = [
        ("tank", ""),
        ("", "pumppump-a"),
        ("pumppump-a", ""),
        ("", "pumppump-b"),
        ("pumppump-b", ""),
        ("", "boiler"),
        ("drum", "header"),
        ("boiler", "drum"),
        ("boiler", "drum"),
        ("", "return"),
        ("return", "tank"),
    ]
    for j in range(3):
        links.extend([("header", "consumer" + str(j)), ("consumer" + str(j), "")])
    for line, (a, b) in zip(pipes, links, strict=True):
        for side, machine, index in [("start", a, 0), ("end", b, -1)]:
            if machine:
                obj = by_id[machine]
                x, y = line["points"][index]
                line[side] = machine
                line[side + "Port"] = [
                    (line["x"] + x - obj["x"]) / obj["w"],
                    (line["y"] + y - obj["y"]) / obj["h"],
                ]
    return Diagram.model_validate(
        dict(
            name="Boiler House & Steam Distribution",
            site_id=s,
            bg_width=1440,
            bg_height=450,
            bg_opacity=0,
            widgets=pipes + widgets,
        )
    ).model_dump(exclude_unset=True)


async def seed(c):
    if await scalar(c, "select count(*) from users"):
        return
    await run(
        c,
        "insert into users(id,name,email,role,password_hash) values(:i,'System Admin',:email,'super_admin',:h)",
        i=uid(),
        email=os.environ["ADMIN_EMAIL"].lower(),
        h=await password(os.environ["ADMIN_PASSWORD"]),
    )
    if not demo() or await scalar(c, "select count(*) from sites"):
        return
    s = "boiler-house"
    await site(
        c,
        Site(
            name="Pune Plant 01",
            customer="Apex Industries",
            location="Pune, Maharashtra",
        ),
        s,
    )
    await run(
        c,
        "update settings set simulator_enabled=true,scenario='mixed' where site_id=:s",
        s=s,
    )
    for j, n in enumerate(
        ["Boiler PLC", "Feedwater PLC", "Steam distribution", "Condensate recovery"], 1
    ):
        await store(
            c,
            Device(
                name=n,
                site_id=s,
                external_id=str(j),
                protocol="Simulation",
                address="SIM-0" + str(j),
            ),
            f"dev-{j}",
        )
    for j, (i, n, unit, lo, hi, v, sw, d, p, *limits) in enumerate(TAGS, 1):
        await store(
            c,
            Tag(
                site_id=s,
                device_id=f"dev-{d}",
                name=n,
                tag_type="analog" if unit else "digital",
                unit=unit,
                precision=p,
                min_value=lo,
                max_value=hi,
                param_name="P" + str(j),
                warning_high=limits[0] if limits else None,
                critical_high=limits[1] if limits else None,
            ),
            i,
        )
        await run(
            c,
            "update tags set config=config || cast(:v as jsonb) where id=:i",
            i=i,
            v=js(dict(demo_value=v, swing=sw)),
        )
    await persist(
        c, s, "steam-distribution", boiler(s), "Steam Tech Controls", True, True
    )


async def main():
    validate_environment()
    async with engine.begin() as c:
        await seed(c)
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
