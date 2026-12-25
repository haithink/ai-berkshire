import pandas as pd
import numpy as np


def weekly(c, h, l, v, b, window=30, volume=2):
    idx = c.index
    cols = c.columns

    c = c.astype(float)
    h = h.astype(float)
    l = l.astype(float)
    v = v.astype(float)

    # ---- 30周均线 ----
    ma30 = c.rolling(window, min_periods=window).mean()
    ma30_up = ma30 >= ma30.shift(4)

    # ---- 突破前26周最高（不含当周），且上周未突破 ----
    prev_high26 = h.rolling(26, min_periods=26).max().shift(1)
    brk = (c > prev_high26) & (c.shift(1) <= prev_high26.shift(1))

    # ---- 成交量条件：量 >= 前4周均量*2，且均量>0 ----
    prev_v4 = v.rolling(4, min_periods=4).mean().shift(1)
    vol_ok = (v >= prev_v4 * volume) & (prev_v4 > 0)

    # ---- 13周收益率减市场收益 ----
    ret13 = c / c.shift(13) - 1.0
    b_ret13 = b.astype(float) / b.astype(float).shift(13) - 1.0
    rs = ret13.sub(b_ret13, axis=0)

    # ---- 指数站上上行30周均线 ----
    b30 = b.astype(float).rolling(window, min_periods=window).mean()
    b_entry_ok = (b.astype(float) > b30) & (b30 > b30.shift(4))
    b_entry_ok = b_entry_ok.reindex(idx)

    # ---- 连续34周有效：c,h,l均非NaN ----
    valid = c.notna() & h.notna() & l.notna()
    valid34 = valid.rolling(34, min_periods=34).sum().eq(34)

    # ---- entry ----
    entry = (
        valid34
        & (v.shift().rolling(4).min()>0)
        & brk
        & (c > ma30)
        & ma30_up
        & vol_ok
        & (rs > 0)
        & b_entry_ok.values[:, None]
    )

    # ---- exit：收盘低于30周均线且均线4周变化 < -1% ----
    ma30_chg = ma30 / ma30.shift(4) - 1.0
    exit_ = valid34 & (c < ma30) & (ma30_chg < -0.01)

    # ---- ATR：14周真实波幅算术均值 ----
    prev_c = c.shift(1)
    tr = pd.DataFrame(
        np.maximum.reduce([
            (h - l).values,
            (h - prev_c).abs().values,
            (l - prev_c).abs().values,
        ]),
        index=idx,
        columns=cols,
    )
    atr = tr.rolling(14, min_periods=14).mean()

    # 统一输出形状与类型
    entry = entry.reindex(index=idx, columns=cols).fillna(False).astype(bool)
    exit_ = exit_.reindex(index=idx, columns=cols).fillna(False).astype(bool)
    rs = rs.reindex(index=idx, columns=cols).astype(float)
    atr = atr.reindex(index=idx, columns=cols).astype(float)

    return entry, exit_, rs, atr
