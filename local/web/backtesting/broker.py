import math

class Broker:
    def __init__(self, p):
        if not isinstance(p, dict) or not isinstance(p.get("codes"), list) or not p["codes"]:
            raise ValueError("invalid config")
        code = str(p["codes"][0])
        self.code = code
        keys = ("initial_cash", "commission_bps", "min_commission",
                "stamp_tax_bps", "slippage_bps", "max_position")
        for k in keys:
            if not isinstance(p.get(k), (int, float)) or not math.isfinite(p[k]):
                raise ValueError("invalid config")
        if p["initial_cash"] < 0 or min(p["commission_bps"], p["min_commission"],
                p["stamp_tax_bps"], p["slippage_bps"], p["max_position"]) < 0:
            raise ValueError("invalid config")
        self.cash = float(p["initial_cash"])
        self.quantity = 0
        self.bought_date = None
        self.trades = []
        self.cbm, self.minc = p["commission_bps"], p["min_commission"]
        self.stb, self.slb, self.maxp = p["stamp_tax_bps"], p["slippage_bps"], p["max_position"]

    def _fee(self, notional, side):
        c = max(self.minc, notional * self.cbm / 10000)
        return c, (notional * self.stb / 10000 if side == "sell" else 0.0)

    def _reject(self, order, bar, reason):
        order.update(status="rejected", reason=reason, attempt_date=bar["date"])

    def _limit_rate(self):
        c = self.code
        if c.startswith(("300", "301", "688", "689")):
            return 0.20
        if c.startswith(("4", "8", "920")):
            return 0.30
        return 0.10

    def execute(self, order, bar, prev_close):
        if order.get("status") != "pending":
            return
        try:
            o, h, l = float(bar["open"]), float(bar["high"]), float(bar["low"])
            vol = float(bar["volume"])
            pc = float(prev_close)
        except (KeyError, TypeError, ValueError):
            self._reject(order, bar, "invalid_bar"); return
        if not all(math.isfinite(x) for x in (o, h, l, vol, pc)):
            self._reject(order, bar, "invalid_bar"); return
        if bar["date"] <= order["signal_date"]:
            self._reject(order, bar, "not_next_bar"); return
        if vol <= 0 or o <= 0 or h <= 0 or l <= 0 or pc <= 0:
            self._reject(order, bar, "invalid_price_or_volume"); return

        tv = float(order.get("target_value", 0))
        if not math.isfinite(tv) or tv < 0:
            self._reject(order, bar, "invalid_target"); return

        eq = self.cash + self.quantity * o
        tv = min(tv, self.maxp * max(eq, 0))
        target = int(math.floor(tv / o / 100) * 100)
        delta = target - self.quantity

        r = self._limit_rate()
        ratio = o / pc - 1.0
        tiny = (h - l) <= max(0.0001, o * 0.00001)
        if delta > 0 and tiny and ratio >= r - 0.003:
            self._reject(order, bar, "limit_up_block"); return
        if delta < 0 and tiny and ratio <= -r + 0.003:
            self._reject(order, bar, "limit_down_block"); return

        if delta == 0:
            order.update(status="cancelled", reason="no_quantity_change")
            return
        side = "buy" if delta > 0 else "sell"
        slip = self.slb / 10000.0
        price = o * (1 + slip) if side == "buy" else o * (1 - slip)
        if price <= 0:
            self._reject(order, bar, "invalid_price"); return

        if side == "buy":
            wanted = min(delta, max(0, int((self.cash + 1e-12) / o / 100) * 100))
            cap_lots = math.floor(max(eq, 0) * self.maxp / o / 100)
            if wanted <= 0 or cap_lots <= 0:
                self._reject(order, bar, "insufficient_cash"); return
            rate = 1 + self.cbm / 10000
            q_aff = math.floor(min(
                self.cash / (price * rate),
                (self.cash - self.minc) / price if self.cash > self.minc else 0
            ) / 100) * 100
            q = min(wanted, int(q_aff))
            if q < 100:
                self._reject(order, bar, "insufficient_cash"); return
            qty = q
        else:
            qty = min(-delta, self.quantity)
            if qty <= 0:
                order.update(status="cancelled", reason="no_quantity_change"); return
            if self.bought_date is not None and self.bought_date >= bar["date"]:
                self._reject(order, bar, "t_plus_1"); return
            if tv == 0:
                qty = self.quantity  # full sell allows odd remainder
            if qty <= 0:
                order.update(status="cancelled", reason="no_quantity_change"); return

        notional = qty * price
        comm, tax = self._fee(notional, side)
        if side == "buy":
            cost = notional + comm
            if cost > self.cash:
                self._reject(order, bar, "insufficient_cash"); return
            new_cash = self.cash - cost
        else:
            proceeds = notional - comm - tax
            if proceeds <= 0:
                self._reject(order, bar, "nonpositive_proceeds"); return
            new_cash = self.cash + proceeds
        if new_cash < 0:
            self._reject(order, bar, "negative_cash"); return

        if side == "buy":
            self.quantity += qty
            self.bought_date = bar["date"]
        else:
            self.quantity -= qty
            if self.quantity == 0:
                self.bought_date = None
        self.cash = new_cash
        order.update(status="filled", fill_date=bar["date"], quantity=qty,
                     side=side, price=price, reason=None)
        self.trades.append({
            "order_id": order.get("id"), "signal_date": order["signal_date"],
            "date": bar["date"], "code": self.code, "side": side,
            "price": price, "quantity": qty, "notional": notional,
            "commission": comm, "stamp_tax": tax,
            "slippage_cost": abs(price - o) * qty, "cash_after": self.cash
        })
