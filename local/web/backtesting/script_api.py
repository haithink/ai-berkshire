import math, copy, re
from numbers import Real
from datetime import date, datetime
from types import SimpleNamespace

class DataAPI:
    def __init__(self, p):
        self.p = dict(p)
        self.codes = list(p['codes'])
        self.day = None
        self.visible = {c: [] for c in self.codes}
        self.today = {}
        self.calendar = []
        self.g = SimpleNamespace()
        self.context = SimpleNamespace(
            current_dt=None, params=copy.deepcopy(p),
            portfolio=SimpleNamespace(
                total_value=p['initial_cash'],
                available_cash=p['initial_cash'],
                positions={}
            )
        )
        self.schedules = []
        self.orders = []
        self.logs = []
        self.records = {}

    def normalize(self, security):
        if not isinstance(security, str):
            raise ValueError("security must be str")
        s = security.strip()
        for suf in ('.XSHG', '.XSHE'):
            if s.endswith(suf):
                s = s[:-len(suf)]
                break
        if not re.fullmatch(r'[0-9]{6}', s) or s not in self.codes:
            raise ValueError("invalid security: %r" % (security,))
        return s

    def _count(self, count):
        if isinstance(count, bool) or not isinstance(count, (int, Real)):
            raise ValueError("count must be int")
        if int(count) != count:
            raise ValueError("count must be int")
        count = int(count)
        if not 1 <= count <= 5000:
            raise ValueError("count must be 1..5000")
        return count

    def _fields(self, fields):
        if fields is None:
            return None
        if isinstance(fields, str):
            fields = [fields]
        if not isinstance(fields, (list, tuple)):
            raise ValueError("fields must be str or sequence")
        fs = list(fields)
        for f in fs:
            if not isinstance(f, str) or f not in ('open','high','low','close','volume','amount'):
                raise ValueError("invalid field: %r" % (f,))
        return fs

    def _frame(self, rows, fields):
        import pandas as pd
        rows = list(rows)
        if not rows:
            return pd.DataFrame(columns=fields, index=pd.DatetimeIndex([], name='date'))
        idx = pd.to_datetime([b['date'] for b in rows])
        data = {}
        for f in fields:
            data[f] = [b.get(f) for b in rows]
        return pd.DataFrame(data, index=idx)

    def history(self, count, unit='1d', field='close', security_list=None, df=True):
        count = self._count(count)
        if unit != '1d':
            raise ValueError("only 1d supported")
        if not isinstance(field, str) or field not in ('open','high','low','close','volume','amount'):
            raise ValueError("invalid field")
        if security_list is None:
            secs = list(self.codes)
        elif isinstance(security_list, str):
            secs = [self.normalize(security_list)]
        elif isinstance(security_list, (list, tuple)):
            secs = [self.normalize(s) for s in security_list]
        else:
            raise ValueError("invalid security_list")
        out = {}
        for s in secs:
            bars = list(self.visible.get(s, []))[-count:]
            out[s] = [b.get(field) for b in bars]
        if not df:
            return {s: list(v) for s, v in out.items()}
        import pandas as pd
        series = []
        for s in secs:
            bars = list(self.visible.get(s, []))[-count:]
            vals = [b.get(field) for b in bars]
            idx = pd.to_datetime([b['date'] for b in bars]) if bars else pd.DatetimeIndex([], name='date')
            series.append(pd.Series(vals, index=idx, name=s))
        if not series:
            return pd.DataFrame(index=pd.DatetimeIndex([], name='date'))
        return pd.concat(series, axis=1).copy()

    def attribute_history(self, security, count, unit='1d', fields=('close',), skip_paused=True, df=True):
        if skip_paused is not True:
            raise NotImplementedError("skip_paused=False not supported")
        count = self._count(count)
        if unit != '1d':
            raise ValueError("only 1d supported")
        s = self.normalize(security)
        fs = self._fields(fields)
        if not fs:
            raise ValueError("fields required")
        bars = list(self.visible.get(s, []))[-count:]
        if not df:
            return {f: [b.get(f) for b in bars] for f in fs}
        return self._frame(bars, fs).copy()

    def _date(self, x):
        if isinstance(x, datetime):
            return datetime(x.year, x.month, x.day)
        if isinstance(x, date):
            return datetime(x.year, x.month, x.day)
        if isinstance(x, str):
            m = re.fullmatch(r'(\d{4})-(\d{2})-(\d{2})(?:T.*)?', x)
            if not m:
                raise ValueError("invalid date: %r" % (x,))
            try:
                return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            except ValueError:
                raise ValueError("invalid date: %r" % (x,))
        raise ValueError("invalid date")

    def get_price(self, security, start_date=None, end_date=None, count=None,
                  frequency='daily', fields=None):
        s = self.normalize(security)
        if frequency not in ('daily', '1d'):
            raise ValueError("only daily supported")
        if isinstance(security, (list, tuple)) or security is None:
            raise ValueError("single security only")
        if start_date is not None and count is not None:
            raise ValueError("start_date and count are ambiguous")
        today = self._date(self.day) if self.day is not None else None
        end = self._date(end_date) if end_date is not None else today
        if end_date is not None:
            if self.day is None or end > today:
                raise ValueError("future date not allowed")
        fs = self._fields(fields)
        if fs is None:
            fs = ['open', 'high', 'low', 'close', 'volume', 'amount']
        if not fs:
            raise ValueError("fields required")
        bars = list(self.visible.get(s, []))
        if start_date is not None:
            st = self._date(start_date)
            bars = [b for b in bars if self._date(b['date']) >= st]
        if end is not None:
            bars = [b for b in bars if self._date(b['date']) <= end]
        if count is not None:
            count = self._count(count)
            bars = bars[-count:]
        return self._frame(bars, fs).copy()


class ScriptAPI(DataAPI):
    """Trusted-code API; not a sandbox."""
    def __init__(self, p):
        super().__init__(p)
        log_methods = {"info": "info", "warn": "warn", "warning": "warn", "error": "error"}
        log = self
        def _log(level):
            def emit(*args):
                if len(log.logs) >= 1000:
                    return
                message = " ".join(str(a) for a in args)[:1000]
                log.logs.append({"date": log.day, "level": log_methods[level], "message": message})
            return emit
        self.log = SimpleNamespace(**{k: _log(k) for k in log_methods})

    @staticmethod
    def _number(value):
        if isinstance(value, bool):
            return None
        try:
            if isinstance(value, Real):
                result = float(value)
                return result if math.isfinite(result) else None
        except (TypeError, ValueError):
            return None
        return None

    def _queue(self, security, kind, amount):
        if self.day is None:
            raise ValueError("orders disallowed during initialization")
        code = self.normalize(security)
        number = self._number(amount)
        if number is None:
            raise ValueError("amount must be finite real")
        if kind in ("target_quantity", "quantity"):
            if not number.is_integer():
                raise ValueError("quantity must be integer")
        if kind in ("target_value", "target_quantity") and number < 0:
            raise ValueError("target must be nonnegative")
        if len(self.orders) >= 20000:
            raise ValueError("order limit reached")
        order = {"id": len(self.orders) + 1, "code": code, "signal_date": self.day,
                 "kind": kind, "amount": number, "status": "pending"}
        self.orders.append(order)
        return copy.deepcopy(order)

    def order_target_value(self, security, value):
        return self._queue(security, "target_value", value)

    def order_value(self, security, value):
        return self._queue(security, "value", value)

    def order_target(self, security, amount):
        return self._queue(security, "target_quantity", amount)

    def order(self, security, amount):
        return self._queue(security, "quantity", amount)

    def record(self, **kwargs):
        if self.day is None:
            raise ValueError("record requires a trading day")
        existing_day = self.day in self.records
        if not existing_day and len(self.records) >= 5000:
            raise ValueError("record date limit reached")
        merged = dict(self.records.get(self.day, {}))
        for key, value in kwargs.items():
            if not isinstance(key, str) or not key or len(key) > 64 or key == "date":
                raise ValueError("invalid key")
            number = self._number(value)
            if number is None:
                raise ValueError("record values must be finite real")
            merged[key] = number
        if not existing_day and len(self.records) < 5000 and len(merged) > 20:
            raise ValueError("record key limit per day exceeded")
        if existing_day and len(merged) > 20:
            raise ValueError("record key limit per day exceeded")
        self.records[self.day] = merged

    def run_daily(self, fn, time="close"):
        if time != "close":
            raise NotImplementedError("only close is supported")
        if not callable(fn):
            raise ValueError("fn must be callable")
        if len(self.schedules) >= 50:
            raise ValueError("schedule limit reached")
        self.schedules.append(fn)

    def set_benchmark(self, security):
        if security != self.p.get("benchmark"):
            raise NotImplementedError("only configured benchmark is supported")

    def get_current_data(self):
        result = {}
        for code in self.codes:
            today = self.today.get(code)
            visible = self.visible.get(code) or []
            last = visible[-1].get("close") if visible else None
            def field(name):
                return today.get(name) if isinstance(today, dict) else None
            result[code] = SimpleNamespace(
                paused=code not in self.today, last_price=last,
                open=field("open"), close=field("close"), high=field("high"),
                low=field("low"), volume=field("volume"))
        return result

    def get_positions(self):
        return copy.deepcopy(self.context.portfolio.positions)

    def exports(self):
        return {
            "history": self.history, "attribute_history": self.attribute_history,
            "get_price": self.get_price, "order_target_value": self.order_target_value,
            "order_value": self.order_value, "order": self.order,
            "order_target": self.order_target, "record": self.record,
            "run_daily": self.run_daily, "set_benchmark": self.set_benchmark,
            "get_current_data": self.get_current_data, "get_positions": self.get_positions,
            "log": self.log, "g": self.g,
        }
