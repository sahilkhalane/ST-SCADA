import csv
from datetime import datetime
from io import BytesIO, StringIO
from zoneinfo import ZoneInfo

from fastapi.responses import Response
from openpyxl import Workbook
from reportlab.lib.pagesizes import A3, landscape
from reportlab.pdfgen.canvas import Canvas


def safe(x, tz):
    if isinstance(x, datetime):
        return x.astimezone(ZoneInfo(tz)).isoformat()
    if isinstance(x, str) and x.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + x
    return x


def export(fmt, headers, records, tz, brand=None):
    heading = (brand or {}).get("report_header", "")
    footer = (brand or {}).get("report_footer", "")
    data = [[safe(x, tz) for x in headers]] + [
        [safe(x, tz) for x in r] for r in records
    ]
    if fmt != "pdf":
        if heading:
            data.insert(0, [safe(heading, tz)])
        if footer:
            data.append([safe(footer, tz)])
    f = BytesIO()
    if fmt == "csv":
        buf = StringIO()
        csv.writer(buf).writerows(data)
        f.write(buf.getvalue().encode("utf-8-sig"))
        mime = "text/csv"
    elif fmt == "xlsx":
        wb = Workbook(write_only=True)
        sheet = wb.create_sheet()
        for n, r in enumerate(data):
            if n and n % 1048575 == 0:
                sheet = wb.create_sheet()
                sheet.append(data[0])
            sheet.append(r)
        wb.save(f)
        mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        from textwrap import wrap

        width, height = landscape(A3)
        pdf = Canvas(f, pagesize=(width, height), pageCompression=1)
        for col in range(1, len(headers), 7):

            def line(r, y):
                pdf.setFont("Helvetica", 8)
                parts = [
                    wrap(str(x) if x is not None else "", width=28)
                    for x in [r[0], *r[col : col + 7]]
                ]
                for j, cell in enumerate(parts):
                    for k, chunk in enumerate(cell):
                        pdf.drawString(22 + j * 144, y - k * 10, chunk)
                return y - max(1, max(map(len, parts))) * 10 - 6

            def page():
                pdf.setFont("Helvetica", 9)
                pdf.drawString(22, 15, footer)
                pdf.setFont("Helvetica-Bold", 13)
                pdf.drawString(
                    22,
                    height - 28,
                    f"{heading or 'ST-SCADA'}   /   {tz}   /   {pdf.getPageNumber()}",
                )
                return line(data[0], height - 50)

            y = page()
            for r in data[1:]:
                if y < 35 + max(len(str(x)) for x in r) // 28 * 10:
                    pdf.showPage()
                    y = page()
                y = line(r, y)
            pdf.showPage()
        pdf.save()
        mime = "application/pdf"
    return Response(
        f.getvalue(),
        media_type=mime,
        headers={"Content-Disposition": f'attachment; filename="ST-SCADA.{fmt}"'},
    )
