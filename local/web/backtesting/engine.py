from .broker import Broker
from .strategies import Context, initialize, handle_data
from .config import metrics

def _warn_once(warnings, seen, msg):
    if msg not in seen:
        seen.add(msg)
        warnings.append(msg)

def _keep(limit):
    if limit <= 0:
        return None
    return -limit

def simulate(p, bars, bm, warnings):
    seen = set()
    start = p.get("start")
    end = p.get("end")
    initial_cash = p["initial_cash"]
    keep = max(251, p.get("slow", 0), p.get("lookback", 0) + 1)

    ctx = Context(p)
    ctx._bars = []
    ctx._target = None
    ctx.cash = initial_cash
    ctx.quantity = 0
    broker = Broker(p)
    broker.cash = initial_cash
    broker.quantity = 0
    broker.trades = []
    initialize(ctx)

    equity = []
    orders = []
    pending = None
    prev_close = None
    next_id = 1
    bm_i = 0
    bm_n = len(bm)
    baseline = None
    first_eq = None
    warned_gap = False

    warm_need = 0
    if p["strategy"] == "ma_cross":
        warm_need = max(warm_need, p["slow"])
    if p["strategy"] == "breakout":
        warm_need = max(warm_need, p["lookback"] + 1)
    warm_count = 0

    requested = [b for b in bars if start <= b["date"] <= end]
    if not requested:
        raise ValueError("no requested bars")

    for bar in bars:
        date = bar["date"]
        if date < start:
            ctx._bars.append(bar)
            if len(ctx._bars) > keep:
                del ctx._bars[:len(ctx._bars) - keep]
            warm_count += 1
            prev_close = bar["close"]
            continue
        if date > end:
            break

        if pending is not None:
            order = pending
            pending = None
            broker.execute(order, bar, prev_close)
            order["execution_date"] = date
            if order["status"] == "pending":
                order["status"] = "rejected"
                order["reason"] = "execution_failed"

        cash = broker.cash
        qty = broker.quantity
        eq = cash + qty * bar["close"]
        equity.append({"date": date, "equity": eq, "cash": cash, "position_value": qty * bar["close"]})
        if first_eq is None:
            first_eq = date

        ctx.cash = cash
        ctx.quantity = qty
        ctx.current_dt = date
        ctx._target = None

        if warm_need and warm_count < warm_need:
            _warn_once(
                warnings, seen,
                "insufficient warmup bars for configured strategy window/breakout"
            )

        handle_data(ctx, bar)
        if len(ctx._bars) > keep:
            del ctx._bars[:len(ctx._bars) - keep]

        if ctx._target is not None:
            order = {
                "id": next_id,
                "signal_date": date,
                "target_value": ctx._target,
                "status": "pending",
                "code": p["codes"][0],
            }
            next_id += 1
            orders.append(order)
            pending = order

        prev_close = bar["close"]
        warm_count += 1

    if pending is not None:
        pending["status"] = "pending"
        pending["reason"] = "end_of_data_no_next_bar"
        warnings.append("pending order at end of data has no next bar")

    bm_dates = [b["date"] for b in bm]
    first_bm_close = None
    bm_start_idx = None
    if first_eq is not None:
        while bm_i < bm_n and bm[bm_i]["date"] < first_eq:
            bm_i += 1
        if bm_i < bm_n:
            first_bm_close = bm[bm_i]["close"]
            bm_start_idx = bm_i
            baseline = first_bm_close

    bm_i = 0 if bm_start_idx is None else 0
    last_idx = -1
    for row in equity:
        d = row["date"]
        while bm_i < bm_n and bm[bm_i]["date"] <= d:
            last_idx = bm_i
            bm_i += 1
        if first_bm_close is None or last_idx < 0:
            row["benchmark"] = None
            continue
        if bm[last_idx]["date"] < d and not warned_gap:
            warned_gap = True
            _warn_once(warnings, seen, "benchmark missing on some equity dates; forward carried")
        if bm[last_idx]["date"] < first_eq:
            row["benchmark"] = None
            continue
        row["benchmark"] = initial_cash * bm[last_idx]["close"] / baseline

    m = metrics(equity, broker.trades, initial_cash)
    summary = dict(m)
    summary.update({
        "initial_cash": initial_cash,
        "final_cash": broker.cash,
        "final_quantity": broker.quantity,
        "trading_days": len(equity),
        "risk_free_rate": 0,
        "annualization_days": 252,
        "units": {
            "total_return": "fraction", "annualized_return": "fraction",
            "max_drawdown": "fraction", "annualized_volatility": "fraction",
            "sharpe": "ratio", "money": "CNY_research_adjusted",
            "quantity": "simulated_shares", "trade_count": "filled_orders",
        },
    })
    return {
        "summary": summary,
        "equity": equity,
        "trades": broker.trades,
        "orders": orders,
    }
