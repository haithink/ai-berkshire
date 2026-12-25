"""Thin educational local research API inspired by common event-driven APIs; not a compatibility claim."""
import math

STRATEGIES = ("buy_hold", "ma_cross", "breakout")


def _mean(values):
    return sum(values) / len(values) if values else float("nan")


class Context:
    def __init__(self, params):
        self.params = params
        self.cash = params["initial_cash"]
        self.quantity = 0
        self.current_dt = None
        self._bars = []
        self._target = None
        self.state = {}

    def history(self, count, field="close"):
        if count <= 0:
            return []
        return [bar[field] for bar in self._bars[-count:]]

    def order_target_value(self, value):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("target value must be a finite nonnegative number")
        if not math.isfinite(value) or value < 0:
            raise ValueError("target value must be a finite nonnegative number")
        self._target = value


def history(context, count, field="close"):
    return context.history(count, field)


def order_target_value(context, value):
    context.order_target_value(value)


def initialize(context):
    context.state.update({"peak": None})


def _entry_value(context):
    return context.cash * context.params["max_position"]


def _buy_hold(context, bar):
    if context.quantity == 0:
        size = _entry_value(context)
        if size > 0:
            order_target_value(context, size)


def _ma_cross(context, bar):
    fast = context.params["fast"]
    slow = context.params["slow"]
    if len(context._bars) < slow:
        return
    f = _mean(context.history(fast))
    s = _mean(context.history(slow))
    if f > s and context.quantity == 0:
        size = _entry_value(context)
        if size > 0:
            order_target_value(context, size)
    elif f <= s and context.quantity > 0:
        order_target_value(context, 0)


def _atr(bars, lookback):
    trs = []
    start = max(1, len(bars) - lookback)
    for i in range(start, len(bars)):
        b, prev = bars[i], bars[i - 1]["close"]
        trs.append(max(b["high"] - b["low"], abs(b["high"] - prev), abs(b["low"] - prev)))
    return _mean(trs)


def _breakout(context, bar):
    lookback = context.params["lookback"]
    if len(context._bars) < lookback + 1:
        return
    prev = context._bars[-(lookback + 1):-1]
    if context.quantity == 0:
        context.state["peak"] = None
        if bar["close"] > max(b["high"] for b in prev):
            size = _entry_value(context)
            if size > 0:
                order_target_value(context, size)
        return
    peak = context.state.get("peak")
    context.state["peak"] = bar["close"] if peak is None else max(peak, bar["close"])
    peak = context.state["peak"]
    atr = _atr(context._bars, lookback)
    stop = peak - context.params["atr_multiple"] * atr
    support = min(b["low"] for b in prev)
    if bar["close"] < stop or bar["close"] < support:
        order_target_value(context, 0)


def handle_data(context, bar):
    context.current_dt = bar["date"]
    context._bars.append(bar)
    name = context.params["strategy"]
    if name not in STRATEGIES:
        raise ValueError("unknown strategy: %r" % (name,))
    {"buy_hold": _buy_hold, "ma_cross": _ma_cross, "breakout": _breakout}[name](context, bar)
