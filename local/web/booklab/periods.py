import pandas as pd

def periods(nav):
    s = pd.Series(nav, dtype=float)
    r = s.pct_change().iloc[1:]
    grp_m = [(r.index[i].strftime('%Y-%m'), r.iloc[i]) for i in range(len(r))]
    grp_y = [(r.index[i].strftime('%Y'), r.iloc[i]) for i in range(len(r))]
    m = {}
    for k, v in grp_m:
        m[k] = (1.0+m.get(k, 0.0)) * (1.0 + v) - 1.0 if k in m else v
    y = {}
    for k, v in grp_y:
        y[k] = (1.0+y.get(k, 0.0)) * (1.0 + v) - 1.0 if k in y else v
    peak = s.cummax()
    dd = s / peak - 1.0
    maxdd = float(-dd.min())
    under = dd < 0
    best = cur = 0
    for u in under:
        cur = cur + 1 if u else 0
        best = max(best, cur)
    return m, y, int(best), maxdd
