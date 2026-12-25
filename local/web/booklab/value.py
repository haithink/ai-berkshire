import numpy as np
import pandas as pd


def rank_value(df, audit=True, cap=30, sector_slots=6):
    d = df.copy()
    for c in ['pb', 'pe', 'yield365', 'sector', 'eq', 'peak', 'profit', 'profit10', 'cash', 'cash10']:
        if c not in d.columns:
            d[c] = np.nan
    if 'big4' not in d.columns:
        d['big4'] = False

    big4 = d['big4'].fillna(False).astype(bool)
    mask = (
        d['pb'].notna() & (d['pb'] > 0) & (d['pb'] <= 1.5)
        & d['peak'].notna() & (d['peak'] > 1)
        & d['yield365'].notna() & (d['yield365'] > 0)
        & d['eq'].notna() & (d['eq'] >= 1e10)
        & d['profit'].notna() & d['profit10'].notna() & (d['profit'] <= d['profit10'])
        & d['cash'].notna() & d['cash10'].notna() & (d['cash'] <= d['cash10'])
        & d['pe'].notna() & d.sector.notna()
    )
    if audit:
        mask &= big4 | (d['eq'] > 5e10)
    x = d[mask].copy()
    if x.empty:
        cols = list(df.columns) + ['score', 'rank_pb', 'rank_pe', 'rank_yield']
        out = pd.DataFrame(columns=list(dict.fromkeys(cols)))
        return out, []

    x['_code'] = x.index.astype(str)
    x['rank_pb'] = x['pb'].rank(method='min', ascending=True)
    pe_adj = x['pe'].where(x['pe'] > 0, np.inf)
    x['_pe_adj'] = pe_adj
    x['rank_pe'] = x['_pe_adj'].rank(method='min', ascending=True)
    x.loc[x.pe<=0,'rank_pe']=len(x)
    x['rank_yield'] = x['yield365'].rank(method='min', ascending=False)
    x['score'] = x['rank_pb'] + x['rank_pe'] + x['rank_yield']
    x = x.sort_values(['score', '_code'], kind='mergesort')

    slots = {}
    selected = []
    sec = x['sector'] if 'sector' in x.columns else pd.Series(np.nan, index=x.index)
    for idx, s in sec.items():
        key = s if pd.notna(s) else '__NA__'
        cnt = slots.get(key, 0)
        if cnt < sector_slots:
            selected.append((idx, key))
            slots[key] = cnt + 1
        if len(selected) >= cap:
            break
    codes = [str(i) for i, _ in selected]
    res = x.drop(columns=['_code', '_pe_adj'], errors='ignore')
    return res, codes


def market_gate(df):
    d = df.copy()
    if 'mc' not in d.columns or 'pb' not in d.columns:
        return np.nan, 0.0, None
    mc = pd.to_numeric(d['mc'], errors='coerce')
    pb = pd.to_numeric(d['pb'], errors='coerce')
    mc_all_pos = bool((mc.notna() & (mc > 0)).all()) if len(d) else False
    cov_mask = mc.notna() & (mc > 0) & pb.notna() & (pb != 0)
    coverage = float(mc[cov_mask].sum()/mc.sum()) if mc_all_pos else 0.0
    if len(d) == 0 or not mc_all_pos or coverage < 0.99:
        return np.nan, coverage, None
    denom = (mc / pb)[cov_mask].sum()
    num = mc[cov_mask].sum()
    if not np.isfinite(denom) or denom <= 0:
        return float(num), coverage, None
    return float(num), coverage, float(num / denom)
