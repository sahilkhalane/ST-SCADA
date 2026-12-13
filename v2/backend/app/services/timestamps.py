from datetime import datetime, timezone


def parse(raw, local=timezone.utc):
    if isinstance(raw, datetime):
        dt = raw
    elif isinstance(raw, (int, float)) or str(raw).strip().lstrip("-").isdigit():
        n = float(raw)
        dt = datetime.fromtimestamp(n / 1000 if abs(n) >= 1e12 else n, tz=timezone.utc)
    else:
        val = str(raw).strip()
        try:
            dt = datetime.fromisoformat(val.replace("Z", "+00:00"))
        except ValueError:
            for fmt in (
                "%d/%m/%Y %H:%M:%S",
                "%m/%d/%Y %H:%M:%S",
                "%Y-%m-%d %H:%M:%S",
                "%d-%m-%Y %H:%M:%S",
                "%Y/%m/%d %H:%M:%S",
                "%d/%m/%Y %H:%M",
                "%d %b %Y %H:%M:%S",
                "%d %B %Y %H:%M:%S",
            ):
                try:
                    dt = datetime.strptime(val, fmt)
                    break
                except ValueError:
                    pass
            else:
                raise ValueError("Invalid timestamp")
    return (dt if dt.tzinfo else dt.replace(tzinfo=local)).astimezone(timezone.utc)
