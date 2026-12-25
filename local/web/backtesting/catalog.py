from .paths import get_center, metadata, safe_path
from .config import _valid_stock, _valid_benchmark

def list_assets(center=None):
    center = get_center(center)
    with center.disk:
        md = metadata(center)
        if not md:
            return []
        companies, indexes, inventory = md
        out = []
        def collect(code, name, asset_type, tradable, benchmark_only, modes):
            src = {}
            avail = []
            for kind, rel in modes:
                inv = by_kind.get((kind, code))
                if not (inv and inv.get("n", 0) > 0):
                    continue
                if not safe_path(center, *rel).is_file():
                    continue
                for k in ("code", "lo", "hi", "n"):
                    if inv.get(k) is None:
                        break
                else:
                    src[kind] = {"first_date": inv["lo"], "last_date": inv["hi"], "rows": inv["n"]}
                    avail.append(kind)
            if not avail:
                return
            out.append({
                "code": str(code),
                "name": str(name),
                "asset_type": asset_type,
                "tradable": tradable and len(avail) == len(modes),
                "benchmark_only": benchmark_only,
                "available_modes": avail,
                "first_date": min(src[m]["first_date"] for m in avail),
                "last_date": max(src[m]["last_date"] for m in avail),
                "source_modes": src,
            })
        by_kind = {}
        for inv in inventory or ():
            kind = inv.get("kind")
            if kind in ("candlestick", "price-fc", "index-total-return", "index-price"):
                by_kind[(kind, inv.get("code"))] = inv
        stock_modes = [("candlestick", ("candlestick", "{code}.parquet")), ("price-fc", ("price-fc", "{code}.parquet"))]
        for code, name in (companies or {}).items():
            if not _valid_stock(code):
                continue
            modes = [(k, (p[0], p[1].format(code=str(code)))) for k, p in stock_modes]
            collect(code, name, "stock", True, False, modes)
        index_modes = [
            ("index-total-return", ("index", "total-return", "{code}.parquet")),
            ("index-price", ("index", "price", "{code}.parquet")),
        ]
        for code, name in (indexes or {}).items():
            if not _valid_benchmark(code):
                continue
            modes = [(k, (p[0], p[1], p[2].format(code=str(code)))) for k, p in index_modes]
            collect(code, name, "index", False, True, modes)
        out.sort(key=lambda d: (d["asset_type"], d["code"]))
        return out
