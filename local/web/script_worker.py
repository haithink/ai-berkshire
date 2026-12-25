"""Private child protocol. Never imports the web server or constructs a data center."""
import io
import json
from pathlib import Path
import sys
import traceback

WEB = Path(__file__).resolve().parent
sys.path.insert(0, str(WEB))
sys.path.insert(0, str(WEB/'backtest_vendor'))


class BoundedText(io.TextIOBase):
    def __init__(self):
        self.parts, self.size = [], 0
    def write(self, value):
        value = str(value)
        if self.size < 64000:
            keep = value[:64000-self.size]
            self.parts.append(keep)
            self.size += len(keep)
        return len(value)
    def flush(self):
        pass


def main():
    protocol = sys.stdout
    output = BoundedText()
    sys.stdout = sys.stderr = output
    try:
        payload = json.loads(sys.stdin.buffer.read(32*1024*1024+1))
        from backtesting.script_engine import simulate_script
        from backtesting import _normalize
        result = simulate_script(payload['params'], payload['series'], payload['benchmark'],
                                 payload['source'], payload['warnings'])
        result['stdout'] = ''.join(output.parts)
        result = dict(ok=True, result=_normalize(result))
    except BaseException as exc:
        tb = traceback.extract_tb(exc.__traceback__)
        frames = [x for x in tb if x.filename in ('strategy.py','<strategy>') or x.filename.endswith('/strategy.py')]
        line = f'策略第{frames[-1].lineno}行：' if frames else ''
        if getattr(exc,'line',None):
            line = f'策略第{exc.line}行：'
        if isinstance(exc, SyntaxError):
            line = f'策略第{exc.lineno}行：'
        result = dict(ok=False, error=(line+type(exc).__name__+'：'+str(exc))[:1000])
    encoded = json.dumps(result, ensure_ascii=False, allow_nan=False)
    if len(encoded.encode('utf-8')) > 16*1024*1024:
        encoded = json.dumps(dict(ok=False, error='结果超过16MB，请减少回测范围或自定义记录。'), ensure_ascii=False)
    protocol.write(encoded)
    protocol.flush()


if __name__ == '__main__':
    main()
