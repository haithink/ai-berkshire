from datetime import date, timedelta
from .catalog import list_assets
from .bars import read_rows
from .paths import safe_path

def _warn(warnings, msg):
    if isinstance(warnings, list):
        warnings.append(msg)

def load(center, p, warnings):
    code = p['codes'][0]
    start, end = p['start'], p['end']
    assets = list_assets(center)
    stock = next((a for a in assets if a.get('code') == code
                  and a.get('asset_type') == 'stock'
                  and a.get('tradable') is True), None)
    if stock is None:
        raise ValueError('unavailable stock: %s' % code)

    warm = (date.fromisoformat(start) - timedelta(days=400)).isoformat()
    with center.disk:
        adj, adj_bad = read_rows(center, ('price-fc', code + '.parquet'), warm, end)
        raw, raw_bad = read_rows(center, ('candlestick', code + '.parquet'), warm, end)
        req = [b for b in adj if b['date'] >= start]
        req.sort(key=lambda b: b['date'])
        if not req:
            raise ValueError('no requested bars for %s' % code)
        if len(req) > 5000:
            raise ValueError('too many bars requested for %s' % code)

        adj_dates = {b['date'] for b in adj}
        raw_dates = {b['date'] for b in raw}
        if adj_dates != raw_dates:
            _warn(warnings, 'adjusted/raw date sets differ for %s' % code)
        if adj_bad > 0 or raw_bad > 0:
            _warn(warnings, 'invalid bars for %s: adjusted=%d raw=%d' % (code, adj_bad, raw_bad))
        if adj_dates != raw_dates:
            common = adj_dates & raw_dates
            req = [b for b in adj if b['date'] >= start and b['date'] in common]
            req.sort(key=lambda b: b['date'])
            if not req:
                raise ValueError('no common bars for %s' % code)
            if len(req) > 5000:
                raise ValueError('too many bars requested for %s' % code)
        if req[0]['date'] > start or req[-1]['date'] < end:
            _warn(warnings, 'partial coverage for %s' % code)

        bm_code = p.get('benchmark')
        bm_source = None
        bm = []
        if bm_code is not None:
            idx = next((a for a in assets if a.get('code') == bm_code
                        and a.get('asset_type') == 'index'), None)
            if idx is None:
                _warn(warnings, 'benchmark index missing: %s' % bm_code)
            else:
                modes = idx.get('available_modes') or []
                choices = [
                    ('index-total-return', 'total-return', 'total_return'),
                    ('index-price', 'price', 'price'),
                ]
                for mode, folder, source in choices:
                    if mode not in modes:
                        continue
                    chosen = ('index', folder, bm_code + '.parquet', source)
                    safe_path(center, chosen[0], chosen[1], chosen[2])
                    try:
                        rows, _ = read_rows(center, (chosen[0], chosen[1], chosen[2]),
                                            warm, end, index=True)
                        if rows:
                            bm = [b for b in rows if b['date'] >= start]
                            bm.sort(key=lambda b: b['date'])
                            bm_source = chosen[3]
                            if bm_source == 'price':
                                _warn(warnings, 'benchmark price mode excludes dividends')
                            if not bm:
                                _warn(warnings, 'benchmark data missing in range: %s' % bm_code)
                                bm = []
                                bm_source = None
                            else:
                                break
                        else:
                            _warn(warnings, 'benchmark data empty: %s' % bm_code)
                    except Exception:
                        _warn(warnings, 'benchmark unavailable: %s' % bm_code)
                        bm = []
                        bm_source = None
                if not bm:
                    _warn(warnings, 'benchmark unavailable in requested range: %s' % bm_code)

        data = {
            'code': code,
            'name': stock.get('name'),
            'source': 'local_parquet',
            'price_mode': 'forward_adjusted',
            'first_date': req[0]['date'],
            'last_date': req[-1]['date'],
            'requested_start': start,
            'requested_end': end,
            'warmup_bars': sum(b['date'] < start and b['date'] in raw_dates for b in adj),
            'invalid_bars': adj_bad + raw_bad,
            'raw_date_match': adj_dates == raw_dates,
            'benchmark_code': bm_code,
            'benchmark_source': bm_source,
        }
    return [b for b in adj if b['date'] in raw_dates], bm, data
