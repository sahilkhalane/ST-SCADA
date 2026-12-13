from app.database.db import now
from app.database.demo import TAGS, boiler
from app.schemas.inputs import Tag
from app.workers.acquisition import simulate


def test_demo():
    doc = boiler("test")
    ids = {t[0] for t in TAGS}
    assert len(doc["widgets"]) == 51
    assert all(w.get("tag_id") in ids or not w.get("tag_id") for w in doc["widgets"])
    assert len({w["id"] for w in doc["widgets"]}) == 51
    t = Tag(
        name="Pressure",
        device_id="1",
        site_id="test",
        warning_high=12,
        critical_high=14,
        max_value=16,
    ).model_dump()
    t.update(id="pressure", demo_value=10.5, swing=0.1, external_id="1")
    for scenario, expected in zip(
        ["normal", "warning", "critical", "offline", "lost", "recovery"],
        ["normal", "warning", "critical", "offline", "lost", "normal"],
    ):
        x = simulate(t, now(), scenario)
        assert (x["status"] if x["quality"] == "good" else x["quality"]) == expected
