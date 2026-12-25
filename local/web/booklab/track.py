import numpy as np
import pandas as pd


def compare(x, y, n=252):
    if not (isinstance(x, pd.Series) and isinstance(y, pd.Series)):
        return None
    if not (isinstance(x.index, pd.DatetimeIndex) and isinstance(y.index, pd.DatetimeIndex)):
        return None
    y_tail = y.iloc[-n - 1:]
    if len(y_tail) < n + 1:
        return None
    joined = x.reindex(y_tail.index)
    if joined.isna().any() or y_tail.isna().any() or min(joined.min(),y_tail.min())<=0:
        return None
    f_rets = joined.pct_change().iloc[1:]
    i_rets = y_tail.pct_change().iloc[1:]
    diff_rets = f_rets - i_rets
    if (f_rets == -1).any() or (i_rets == -1).any():
        return None
    fund_cum = float(joined.iloc[-1] / joined.iloc[0] - 1)
    index_cum = float(y_tail.iloc[-1] / y_tail.iloc[0] - 1)
    te = float(diff_rets.std(ddof=1) * np.sqrt(252))
    corr = float(f_rets.corr(i_rets))
    rms = float(np.sqrt(np.mean(diff_rets ** 2)))
    return {
        "fund": fund_cum,
        "index": index_cum,
        "diff": float(fund_cum - index_cum),
        "te": te,
        "corr": corr,
        "rms": rms,
        "start": str(y_tail.index[0].date()),
        "end": str(y_tail.index[-1].date()),
    }


# 极简测试
idx = pd.bdate_range("2024-01-01", periods=5)
a = pd.Series([1.0, 1.01, 1.02, 1.03, 1.04], index=idx)
b = pd.Series([100.0, 101.0, 102.0, 103.0, 104.0], index=idx)
r = compare(a, b, n=4)
assert r is not None and set(r) == {"fund", "index", "diff", "te", "corr", "rms", "start", "end"}
assert abs(r["diff"] - (r["fund"] - r["index"])) < 1e-12
assert compare(a, b, n=10) is None
assert compare(a.drop(idx[2]), b, n=4) is None
