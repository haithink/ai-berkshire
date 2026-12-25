"""DeepSeek implementation, reviewed schema and job IDs."""
import json
import logging
import threading
import uuid
from datetime import date, datetime, timedelta, timezone

from backtest_storage import Store


class BacktestService:
    def __init__(self, center, root=None, runner=None):
        self.center = center
        self.root = root if root is not None else center.root / "Backtests"
        self.store = Store(self.root)
        self._runner = runner
        self._lock = threading.RLock()
        self.active = None
        self._params = None
        self._cancel = threading.Event()
        self.scripts = Store(self.root.parent / 'Strategies')

    @classmethod
    def config(cls):
        return {
            "assets": [],
            "strategies": [
                {"id": "python", "name": "自编Python策略"},
                {"id": "buy_hold", "name": "买入持有"},
                {"id": "ma_cross", "name": "均线交叉"},
                {"id": "breakout", "name": "突破与ATR跟踪"},
            ],
            "defaults": {
                "start": (date.today() - timedelta(days=365 * 5)).replace(month=1, day=1).isoformat(),
                "end": (date.today() - timedelta(days=1)).isoformat(),
                "initial_cash": 100000,
                "strategy": "python",
            },
        }

    def start(self, params):
        if not isinstance(params, dict):
            raise ValueError("params must be a dict")
        allowed = {"codes", "start", "end", "strategy", "initial_cash", "commission_bps",
                   "min_commission", "stamp_tax_bps", "slippage_bps", "fast", "slow",
                   "lookback", "atr_multiple", "benchmark", "max_position",
                   "source", "script_name", "timeout_seconds"}
        extra = set(params) - allowed
        if extra:
            raise ValueError("invalid keys: " + ", ".join(sorted(extra)))
        cfg = self.config()["defaults"]
        p = json.loads(json.dumps(params,allow_nan=False))
        if not isinstance(p.get("codes"),list) or not 1<=len(p['codes'])<=20 or not all(isinstance(c,str) for c in p['codes']):
            raise ValueError("第一版请选择一只本地股票。")
        p.setdefault("strategy", 'ma_cross')
        p.setdefault("start", cfg["start"])
        p.setdefault("end", cfg["end"])
        p.setdefault("initial_cash", cfg["initial_cash"])
        if p["strategy"] not in ("python","buy_hold","ma_cross","breakout"):raise ValueError("未知策略。")
        if p['strategy']=='python':
            from script_runner import validate_script
            p=validate_script(p)
        elif len(p['codes'])!=1:
            raise ValueError('预设策略一次仅支持一只股票，请选择自编Python策略运行组合。')
        with self._lock:
            if self.active is not None:
                raise ValueError("已有回测正在运行。")
            self.center.check()
            job_id = uuid.uuid4().hex[:24]
            record = {
                "id": job_id,
                "created": datetime.now(timezone.utc).isoformat(),
                "status": "running",
                "code": ','.join(p["codes"]),
                "strategy": p["strategy"],
                "params": p,
            }
            self.store.write(record)
            self.active = job_id
            self._params = p
            self._cancel.clear()
        t = threading.Thread(target=self._run, args=(job_id, p), daemon=True)
        t.start()
        return {"id": job_id}

    def _run(self, job_id, params):
        try:
            runner = self._runner
            if runner is None:
                if params['strategy']=='python':
                    from script_runner import run_script_backtest
                    result=run_script_backtest(params,center=self.center,cancel=self._cancel)
                else:
                    from backtesting import run_backtest
                    result=run_backtest(params,center=self.center)
            else:
                result = runner(params, center=self.center)
            rec = self._get(job_id)
            rec["status"] = "done"
            rec["result"] = result
            self.store.write(rec)
        except Exception as exc:
            logging.exception("backtest %s failed", job_id)
            try:
                rec = self._get(job_id)
                rec["status"] = "failed"
                rec["error"] = str(exc)[:1000] if params['strategy']=='python' else f"{type(exc).__name__}：参数或本地数据不可用，请检查运行记录。"
                self.store.write(rec)
            except Exception:
                logging.exception("failed to persist failure for %s", job_id)
        finally:
            with self._lock:
                if self.active == job_id:
                    self.active = None
                    self._params = None

    def _get(self, job_id):
        rec = self.store.read(job_id)
        if not isinstance(rec, dict):
            raise KeyError(job_id)
        return rec

    def status(self, job_id):
        with self._lock:
            rec = self._get(job_id)
            if rec.get("status") == "running" and self.active != job_id:
                rec["status"] = "failed"
                rec["error"] = "服务重启已中断"
                self.store.write(rec)
        meta = {k: v for k, v in rec.items() if k not in ("result", "params")}
        meta.setdefault("status", rec.get("status"))
        return meta

    def result(self, job_id):
        st = self.status(job_id)
        if st.get("status") != "done":
            raise ValueError("回测尚未完成。")
        rec = self._get(job_id)
        return rec.get("result")

    def history(self):
        items = self.store.history()
        out = []
        for item in items or []:
            out.append({k: v for k, v in item.items() if k not in ("params", "result")})
        return out

    def cancel(self, job_id):
        with self._lock:
            if job_id!=self.active or not self._params or self._params['strategy']!='python':
                raise ValueError('没有可停止的Python回测。')
            self._cancel.set()
        return {'ok':True}

    def save_script(self, body):
        source,name=body.get('source'),body.get('name','我的Python策略')
        if not isinstance(source,str) or not source.strip() or len(source)>64000:
            raise ValueError('策略源码应为1至64000字符。')
        if not isinstance(name,str) or not 1<=len(name.strip())<=80:
            raise ValueError('策略名称应为1至80字符。')
        self.center.check()
        job_id=uuid.uuid4().hex[:24]
        self.scripts.write(dict(id=job_id,created=datetime.now(timezone.utc).isoformat(),
            status='saved',code='',strategy='python',params=dict(name=name.strip(),source=source)))
        return {'id':job_id}

    def list_scripts(self):
        return [dict(id=r['id'],created=r['created'],name=r.get('params',{}).get('name','Python策略'))
                for r in self.scripts.history()]

    def get_script(self, job_id):
        r=self.scripts.read(job_id)
        return dict(id=r['id'],created=r['created'],**r['params'])
