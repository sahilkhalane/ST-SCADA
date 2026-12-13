"""Bounded memory CSV export. Database streaming cursor lives for the response."""

import csv
import io

from fastapi.responses import StreamingResponse
from sqlalchemy import text

from app.reports.export import safe


async def csv_download(c, params, tags, tz, brand, tag=None):
    # Both forms preserve duplicate readings at one timestamp.
    statement = "select ts,tag_id,value,status,quality from readings where site_id=:s and ts between :a and :b"
    if tag:
        statement += " and tag_id=:i"
        params = {**params, "i": tag["id"]}
    statement += " order by ts,sample_id,tag_id"

    async def chunks():
        buf = io.StringIO()
        writer = csv.writer(buf)

        def emit(row):
            writer.writerow([safe(x, tz) for x in row])

        def take():
            value = buf.getvalue()
            buf.seek(0)
            buf.truncate()
            return value

        buf.write("\ufeff")
        if brand.get("report_header"):
            emit([brand["report_header"]])
        emit(
            ["Timestamp", tag["name"], "Status", "Quality", "Unit"]
            if tag
            else ["Timestamp"] + [f"{t['name']} ({t['unit']})" for t in tags]
        )
        yield take()
        prior = None
        bucket = {}

        def flush():
            for i in range(max(map(len, bucket.values()), default=0)):
                emit(
                    [prior]
                    + [
                        bucket[t["id"]][i] if len(bucket.get(t["id"], ())) > i else None
                        for t in tags
                    ]
                )

        async with c.stream(
            text(statement), params, execution_options={"yield_per": 2000}
        ) as stream:
            async for ts, tid, value, status, quality in stream:
                if tag:
                    emit([ts, value, status, quality, tag["unit"]])
                else:
                    if prior != ts:
                        flush()
                        bucket = {}
                        prior = ts
                    bucket.setdefault(tid, []).append(value)
                if buf.tell() >= 65536:
                    yield take()
        flush()
        if brand.get("report_footer"):
            emit([brand["report_footer"]])
        yield take()

    return StreamingResponse(
        chunks(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="ST-SCADA.csv"'},
    )
