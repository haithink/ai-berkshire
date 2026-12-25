import json, math
from datetime import date
from .paths import safe_path

def read_rows(center, parts, lo, hi, index=False):
    with center.disk:
        path = safe_path(center, *parts)
        if not path.is_file():
            return [], 0
        rows = center.sql().execute(
            "SELECT day,body FROM read_parquet(?) WHERE day>=? AND day<=? ORDER BY day,pos LIMIT 5401",
            [str(path), lo, hi],
        ).fetchall()
        if len(rows) > 5400:
            raise ValueError("too many rows")
        bars, invalid, seen = [], 0, set()
        for day, body in rows:
            try:
                if not isinstance(day, str) or date.fromisoformat(day).isoformat() != day:
                    raise ValueError("bad day")
                if not isinstance(body, str):
                    raise ValueError("bad body")
                data = json.loads(body)
                if not isinstance(data, dict):
                    raise ValueError("not dict")
                expected = path.stem
                for identity_key in ("stockCode", "indexCode"):
                    if identity_key in data and str(data[identity_key]) != expected:
                        raise ValueError("security identity mismatch")
                if "date" in data and str(data["date"])[:10] != day:
                    raise ValueError("date mismatch")
                if index:
                    close = data["close"]
                    if isinstance(close, bool) or not math.isfinite(close) or close <= 0:
                        raise ValueError("bad close")
                    bar = {
                        "date": day, "open": float(close), "close": float(close),
                        "high": float(close), "low": float(close),
                        "volume": 1.0, "amount": 0.0,
                    }
                else:
                    o, c, h, l, v = (data[k] for k in ("open", "close", "high", "low", "volume"))
                    vals = (o, c, h, l, v)
                    if any(isinstance(x, bool) or not isinstance(x, (int, float)) for x in vals):
                        raise ValueError("bad numeric")
                    if any(not math.isfinite(x) for x in vals):
                        raise ValueError("nonfinite")
                    if any(x <= 0 for x in (o, c, h, l, v)):
                        raise ValueError("nonpositive")
                    if h < max(o, c, l) or l > min(o, c, h):
                        raise ValueError("bad range")
                    a = data.get("amount", 0)
                    if a is None:
                        a = 0
                    if isinstance(a, bool) or not isinstance(a, (int, float)) or not math.isfinite(a) or a < 0:
                        a = 0
                    bar = {
                        "date": day, "open": float(o), "close": float(c),
                        "high": float(h), "low": float(l),
                        "volume": float(v), "amount": float(a),
                    }
            except (ValueError, TypeError, KeyError):
                invalid += 1
                continue
            if day in seen:
                raise ValueError("duplicate day")
            seen.add(day)
            bars.append(bar)
        return bars, invalid
