import builtins, types

class StrategyError(RuntimeError):
    def __init__(self, phase, exc, line=None):
        self.phase = phase
        self.original_type = type(exc).__name__
        msg = str(exc)
        if len(msg) > 300:
            msg = msg[:300]
        self.line = line
        super().__init__(f"{phase} <strategy>:{line}: {self.original_type}: {msg}")

class ScriptRuntime:
    """Run strategy source only in a dedicated, externally bounded worker.
    This module provides no timeout or isolation."""
    def __init__(self, source, api):
        if not isinstance(source, str) or len(source) > 64000:
            raise StrategyError("compile", ValueError("source must be str <=64000 chars"))
        self._source = source
        self._api = api
        self._ns = None
        self._code = None
        self._compile()
        self._exec()

    def _line_from_tb(self, tb):
        line = None
        while tb is not None:
            if tb.tb_frame.f_code.co_filename == "<strategy>":
                line = tb.tb_lineno
            tb = tb.tb_next
        return line

    def _compile(self):
        try:
            self._code = compile(self._source, "<strategy>", "exec")
        except SyntaxError as e:
            raise StrategyError("compile", e, e.lineno)
        except Exception as e:
            raise StrategyError("compile", e, getattr(e, "lineno", None))

    def _hook_import(self, name, globals=None, locals=None, fromlist=(), level=0):
        if name == "jqdata" and level == 0:
            exports = self._api.exports()
            mod = types.ModuleType("jqdata")
            for k, v in exports.items():
                setattr(mod, k, v)
            mod.__all__ = [k for k in exports if not k.startswith("_")]
            return mod
        return self._orig_import(name, globals, locals, fromlist, level)

    def _exec(self):
        self._orig_import = builtins.__import__
        b = dict(vars(builtins))
        b["__import__"] = self._hook_import
        ns = {
            "__name__": "__strategy__",
            "__builtins__": b,
            "__file__": "<strategy>",
        }
        try:
            exec(self._code, ns, ns)
        except Exception as e:
            line = self._line_from_tb(e.__traceback__)
            raise StrategyError("exec", e, line)
        self._ns = ns
        if "before_trading_start" in ns:
            raise StrategyError("exec", NotImplementedError("before_trading_start not supported"), None)

    def _get(self, name, required_args):
        fn = self._ns.get(name)
        if fn is None:
            return None
        if not callable(fn):
            raise StrategyError("callback", TypeError(f"{name} is not callable"), None)
        return fn

    def _call(self, phase, fn, *args):
        try:
            return fn(*args)
        except StrategyError:
            raise
        except Exception as e:
            line = self._line_from_tb(e.__traceback__)
            raise StrategyError(phase, e, line)

    def initialize(self):
        fn = self._get("initialize", 1)
        if fn is not None:
            self._call("initialize", fn, self._api.context)

    def handle_data(self, data):
        fn = self._get("handle_data", 2)
        if fn is not None:
            self._call("handle_data", fn, self._api.context, data)

    def after_trading_end(self):
        fn = self._get("after_trading_end", 1)
        if fn is not None:
            self._call("after_trading_end", fn, self._api.context)

    def close_callbacks(self):
        schedules = getattr(self._api, "schedules", None) or []
        snapshot = list(schedules)
        for fn in snapshot:
            if fn is None:
                continue
            if not callable(fn):
                raise StrategyError("close_callbacks", TypeError("schedule callback is not callable"), None)
            self._call("close_callbacks", fn, self._api.context)
