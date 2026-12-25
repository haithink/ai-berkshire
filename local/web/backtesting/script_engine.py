import math, copy, datetime
from types import SimpleNamespace
from .broker import Broker
from .config import validate, metrics
from .script_api import ScriptAPI
from .script_runtime import ScriptRuntime


def iso(s):
    if not isinstance(s, str) or len(s) != 10:
        raise ValueError("invalid ISO date")
    if datetime.date.fromisoformat(s).isoformat() != s:
        raise ValueError("invalid ISO date")
    return s


def normalize_params(p):
    if not isinstance(p, dict):
        raise ValueError("params must be dict")
    raw_codes = p.get("codes")
    if not isinstance(raw_codes, list) or not (1 <= len(raw_codes) <= 20):
        raise ValueError("codes must be list of 1..20")
    codes = []
    for c in raw_codes:
        if not isinstance(c, str):
            raise ValueError("code must be string")
        base = c
        for suffix in (".XSHG", ".XSHE"):
            if base.endswith(suffix):
                base = base[: -len(suffix)]
                break
        if len(base) != 6 or not base.isascii() or not base.isdigit():
            raise ValueError("code must be ASCII 6 digits")
        if base in codes:
            raise ValueError("duplicate code")
        codes.append(base)

    known = {}
    for k, v in p.items():
        if k not in ("start", "end", "initial_cash", "commission_bps", "min_commission",
                     "stamp_tax_bps", "slippage_bps", "max_position", "fast", "slow",
                     "lookback", "atr_multiple", "benchmark"):
            continue
        if k in ("start", "end"):
            known[k] = iso(v)
        else:
            known[k] = v

    first = None
    for code in codes:
        kw = dict(known)
        kw["codes"] = [code]
        kw["strategy"] = "buy_hold"
        result = validate(kw)
        if first is None:
            first = result

    out = copy.deepcopy(p)
    for k, v in first.items():
        if k in ("codes", "strategy"):
            continue
        out[k] = copy.deepcopy(v)
    out["codes"] = codes
    out["strategy"] = "script"
    return out


from numbers import Real

def _finite(v, positive=False):
    if isinstance(v, bool) or not isinstance(v, Real):
        raise ValueError("invalid number")
    v = float(v)
    if not math.isfinite(v) or (positive and v <= 0) or (not positive and v < 0):
        raise ValueError("invalid number")
    return v

def prepare_series(p, series, bm):
    if not isinstance(p, dict) or not isinstance(p.get("codes"), (list, tuple)):
        raise ValueError("bad p")
    codes = list(p["codes"])
    start, end = iso(p.get("start")), iso(p.get("end"))
    if not isinstance(series, dict) or set(series.keys()) != set(codes):
        raise ValueError("series keys mismatch")
    warm = (datetime.date.fromisoformat(start) - datetime.timedelta(days=400)).isoformat()
    required = ("date", "open", "close", "high", "low", "volume")
    norm = {}
    for code in codes:
        bars = series[code]
        if not isinstance(bars, list) or len(bars) > 5400:
            raise ValueError("bad bars")
        seen, kept = set(), []
        for b in bars:
            if not isinstance(b, dict):
                raise ValueError("bad bar")
            d = iso(b.get("date"))
            if d in seen:
                raise ValueError("duplicate date")
            seen.add(d)
            if not (warm <= d <= end):
                continue
            for k in required:
                if k not in b:
                    raise ValueError("missing field")
            o, c, h, l, v = (_finite(b[k], True) for k in ("open", "close", "high", "low", "volume"))
            if h < max(o, c) or l > min(o, c) or h < l:
                raise ValueError("incoherent ohlc")
            a = b.get("amount", 0)
            if a is None:
                a = 0
            a = _finite(a)
            kept.append({"date": d, "open": o, "close": c, "high": h, "low": l, "volume": v, "amount": a})
        kept.sort(key=lambda x: x["date"])
        norm[code] = kept
    cal = set()
    for code in codes:
        cal.update(x["date"] for x in norm[code] if start <= x["date"] <= end)
    if not cal or len(cal) > 5000:
        raise ValueError("bad calendar")
    cal = sorted(cal)
    bm = [] if bm is None else bm
    if not isinstance(bm, list) or len(bm) > 5400:
        raise ValueError("bad bm")
    bnorm, seen, first = [], set(), cal[0]
    for row in bm:
        if not isinstance(row, dict):
            raise ValueError("bad bm row")
        d = iso(row.get("date"))
        if d in seen:
            raise ValueError("duplicate bm date")
        seen.add(d)
        c = _finite(row.get("close"), True)
        if first <= d <= end:
            bnorm.append({"date": d, "close": c})
    bnorm.sort(key=lambda x: x["date"])
    return norm, bnorm, cal

def position_snapshot(bank, brokers, marks, avg, day):
    if not isinstance(brokers, dict):
        raise ValueError("brokers must be dict")
    bank = _finite(bank)
    total = bank
    positions = {}
    for code, br in brokers.items():
        q = getattr(br, "quantity")
        if isinstance(q, bool) or not isinstance(q, (int, float)) or q <= 0:
            continue
        q = int(q)
        last = float(marks.get(code, 0) or 0)
        value = q * last
        total += value
        bd = getattr(br, "bought_date", None)
        closeable = q if bd is None or bd < day else 0
        positions[code] = SimpleNamespace(
            security=code, total_amount=q, closeable_amount=closeable,
            price=last, value=value, avg_cost=avg.get(code, 0))
    return SimpleNamespace(total_value=total, available_cash=bank, positions=positions)


def target_quantity(o,held,opening):
    kind=o["kind"];amount=o["amount"]
    if kind=="target_value":
        return int(math.floor(max(amount,0)/opening/100)*100)
    if kind=="target_quantity":
        return int(math.floor(max(amount,0)/100)*100)
    if kind=="quantity":
        delta=amount
    elif kind=="value":
        delta=amount/opening
    else:
        raise ValueError("unsupported kind")
    if delta>0:
        return int(held+math.floor(delta/100)*100)
    qty=abs(delta)
    if qty>=held:
        return 0
    return int(max(0,held-math.floor(qty/100)*100))

def cap_buy(p,bank,brokers,marks,opening):
    currentpos=0.0
    for code,br in brokers.items():
        currentpos+=br.quantity*marks.get(code,0)
    equity=bank+currentpos
    m=p["max_position"]
    A=m*equity-currentpos
    s=p["slippage_bps"]/10000
    r=p["commission_bps"]/10000
    buyprice=opening*(1+s)
    d1=opening+m*opening*s
    d2=opening+m*(opening*s+buyprice*r)
    x1=(A-m*p["min_commission"])/d1
    x2=A/d2
    x=min(x1,x2)
    return int(max(0,math.floor(x/100)*100)) if x>0 else 0


def execute_order(p, brokers, bank, marks, avg, o, bar, prev_close, trades):
    b = brokers[o['code']]
    oldqty = b.quantity
    target = target_quantity(o, oldqty, bar['open'])
    o['requested_target_quantity'] = target
    o['execution_date'] = bar['date']
    if target > oldqty:
        newadd = min(target - oldqty, cap_buy(p, bank, brokers, marks, bar['open']))
        if newadd < 100:
            o.update(status='rejected', reason='max_position_limit')
            o['attempt_date'] = bar['date']
            return bank
        target = oldqty + newadd
    o['target_value'] = math.nextafter(target * bar['open'], math.inf) if target > 0 else 0
    b.cash = bank
    b.maxp = 1.0
    n = len(b.trades)
    b.execute(o, bar, prev_close if prev_close is not None else bar['open'])
    if len(b.trades) > n:
        t = b.trades[-1]
        if len(trades) >= 20000:
            raise ValueError('trade limit reached')
        trades.append(dict(t))
        code = o['code']
        if t['side'] == 'buy':
            avg[code] = (oldqty * avg.get(code, 0) + t['notional'] + t['commission']) / b.quantity
        elif b.quantity == 0:
            avg[code] = 0
    return b.cash


def simulate_script(p, series, bm, source, warnings):
    if not isinstance(warnings, list):
        raise ValueError('warnings must be a list')
    p = normalize_params(p)
    norm, bnorm, cal = prepare_series(p, series, bm)
    codes = sorted(norm)
    start = p.get('start')
    bank = p['initial_cash']
    brokers = {c: Broker({**p, 'codes': [c], 'max_position': 1}) for c in codes}
    avg, marks, trades, equity = {}, {}, [], []
    pending = {c: [] for c in codes}
    bar_index = {}
    for c in codes:
        idx = {}
        for b in norm[c]:
            idx[b.date if hasattr(b, 'date') else b['date']] = b
        bar_index[c] = idx
        pre = [idx[d] for d in sorted(idx) if d < start]
        if pre:
            marks[c] = pre[-1].close if hasattr(pre[-1], 'close') else pre[-1]['close']
    api = ScriptAPI(p)
    rt = ScriptRuntime(source, api)
    rt.initialize()
    for c in codes:
        pre = [bar_index[c][d] for d in sorted(bar_index[c]) if d < start]
        api.visible[c] = copy.deepcopy(pre)
    api.context.current_dt = None
    cursor = 0
    bptr = 0
    bbase = None
    if p.get('benchmark') is not None and not bnorm:
        warnings.append('基准指定但为空，benchmark 保持 null')
    if bnorm:
        bptr = -1
        bbase = bnorm[0]['close']
    warned_gap = False
    for day in cal:
        today = {c: bar_index[c][day] for c in codes if day in bar_index[c]}
        openmarks = dict(marks)
        for c, b in today.items():
            openmarks[c] = b.open if hasattr(b, 'open') else b['open']
        ready = sorted((o for c in today for o in pending[c]), key=lambda o: o['id'])
        for c in today:
            pending[c] = []
        for o in ready:
            c = o['code']
            bank = execute_order(p, brokers, bank, openmarks, avg, o, today[c], marks.get(c), trades)
        for c, b in today.items():
            marks[c] = b.close if hasattr(b, 'close') else b['close']
            api.visible[c].append(copy.deepcopy(b))
        api.today = copy.deepcopy(today)
        api.day = day
        api.calendar.append(day)
        api.context.current_dt = datetime.datetime.fromisoformat(day)
        api.context.portfolio = position_snapshot(bank, brokers, marks, avg, day)
        port = api.context.portfolio
        equity.append({'date': day, 'equity': port.total_value, 'cash': bank,
                       'position_value': port.total_value - bank, 'benchmark': None})
        rt.handle_data(api.get_current_data())
        rt.close_callbacks()
        rt.after_trading_end()
        new = api.orders[cursor:]
        for o in new:
            oc = getattr(o, 'code', None) or o.get('code')
            pending[oc].append(o)
        cursor = len(api.orders)
    for c, lst in pending.items():
        for o in lst:
            o['reason'] = 'end_of_data_no_next_bar'
        if lst:
            warnings.append(f'{c} 有 {len(lst)} 笔订单在数据结束后仍 pending')
    if bnorm and bptr < 0:
        bptr = 0
    for row in equity:
        if not bnorm:
            continue
        while bptr + 1 < len(bnorm) and bnorm[bptr + 1]['date'] <= row['date']:
            bptr += 1
        if bnorm[bptr]['date'] > row['date'] or row['date'] < start:
            continue
        if bnorm[bptr]['date'] < row['date'] and not warned_gap:
            warnings.append('基准存在缺日，benchmark 向前沿用最近 close')
            warned_gap = True
        if bbase:
            row['benchmark'] = p['initial_cash'] * bnorm[bptr]['close'] / bbase
    summary = metrics(equity, trades, p['initial_cash'])
    final_port = position_snapshot(bank, brokers, marks, avg, cal[-1])
    summary.update({'initial_cash': p['initial_cash'], 'final_cash': bank,
                    'final_quantity': sum(getattr(b, 'quantity', 0) or 0 for b in brokers.values()),
                    'trading_days': len(equity), 'risk_free_rate': 0.0, 'annualization_days': 252,
                    'units': {'total_return': 'fraction', 'annualized_return': 'fraction',
                              'max_drawdown': 'fraction', 'annualized_volatility': 'fraction',
                              'sharpe': 'ratio', 'money': 'CNY_research_adjusted'}})
    positions = {c: vars(pos) for c, pos in final_port.positions.items()}
    records = [{'date': d, **v} for d, v in api.records.items()]
    warnings.append('研究性模拟：使用前复权价格，无安全沙箱，不可用于实盘')
    return {'summary': summary, 'equity': equity, 'trades': trades, 'orders': api.orders,
            'logs': api.logs, 'records': records, 'positions': positions, 'warnings': warnings}
