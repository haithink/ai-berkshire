"""Local trusted Python strategies: parent-only data loading and bounded child execution."""
import ast
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from backtesting.config import validate
from backtesting.loader import load

WEB = Path(__file__).resolve().parent
SCRIPT_KEYS = {'source', 'script_name', 'timeout_seconds'}


def validate_script(params):
    if not isinstance(params, dict):
        raise ValueError('策略参数须为对象。')
    source = params.get('source')
    if not isinstance(source, str) or not source.strip() or len(source) > 64000:
        raise ValueError('Python策略应为1至64000个字符。')
    try:
        ast.parse(source, filename='strategy.py')
    except SyntaxError as exc:
        raise ValueError(f'策略第{exc.lineno}行语法错误：{exc.msg}') from None
    codes = params.get('codes')
    if not isinstance(codes, list) or not 1 <= len(codes) <= 20 or not all(isinstance(c,str) for c in codes) or len(set(codes)) != len(codes):
        raise ValueError('请选择1至20只不重复的A股股票。')
    base = {k: v for k, v in params.items() if k not in SCRIPT_KEYS}
    base['strategy'] = 'buy_hold'
    first = None
    for code in codes:
        p = validate(dict(base, codes=[code]))
        if first is None:
            first = p
    name = params.get('script_name', '我的Python策略')
    timeout = params.get('timeout_seconds', 60)
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
        raise ValueError('策略名称应为1至80个字符。')
    if type(timeout) is not int or not 5 <= timeout <= 120:
        raise ValueError('策略执行时限须为5至120秒。')
    first.update(codes=list(codes), strategy='python', source=source,
                 script_name=name.strip(), timeout_seconds=timeout)
    return first


class ProcessJob:
    """Windows Job Object: kill on close, one process, 1GiB process memory."""
    def __init__(self, proc):
        self.handle = None
        if os.name != 'nt':
            return
        import ctypes as c
        from ctypes import wintypes as w
        class BASIC(c.Structure):
            _fields_ = [('PerProcessUserTimeLimit', c.c_longlong), ('PerJobUserTimeLimit', c.c_longlong),
                        ('LimitFlags', w.DWORD), ('MinimumWorkingSetSize', c.c_size_t),
                        ('MaximumWorkingSetSize', c.c_size_t), ('ActiveProcessLimit', w.DWORD),
                        ('Affinity', c.c_size_t), ('PriorityClass', w.DWORD), ('SchedulingClass', w.DWORD)]
        class IO(c.Structure):
            _fields_ = [(n, c.c_ulonglong) for n in ('ReadOperationCount', 'WriteOperationCount',
                        'OtherOperationCount', 'ReadTransferCount', 'WriteTransferCount', 'OtherTransferCount')]
        class EXT(c.Structure):
            _fields_ = [('BasicLimitInformation', BASIC), ('IoInfo', IO),
                        ('ProcessMemoryLimit', c.c_size_t), ('JobMemoryLimit', c.c_size_t),
                        ('PeakProcessMemoryUsed', c.c_size_t), ('PeakJobMemoryUsed', c.c_size_t)]
        k = c.WinDLL('kernel32', use_last_error=True)
        k.CreateJobObjectW.argtypes = [c.c_void_p, w.LPCWSTR]
        k.CreateJobObjectW.restype = w.HANDLE
        k.SetInformationJobObject.argtypes = [w.HANDLE, c.c_int, c.c_void_p, w.DWORD]
        k.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
        k.CloseHandle.argtypes = [w.HANDLE]
        handle = k.CreateJobObjectW(None, None)
        info = EXT()
        info.BasicLimitInformation.LimitFlags = 0x2000 | 0x8 | 0x100
        info.BasicLimitInformation.ActiveProcessLimit = 1
        info.ProcessMemoryLimit = 1024 ** 3
        if not handle or not k.SetInformationJobObject(handle, 9, c.byref(info), c.sizeof(info)) or not k.AssignProcessToJobObject(handle, w.HANDLE(int(proc._handle))):
            if handle:
                k.CloseHandle(handle)
            raise RuntimeError('无法为策略设置进程资源限制。')
        self.handle, self.kernel = handle, k

    def close(self):
        if self.handle is not None:
            self.kernel.CloseHandle(self.handle)
            self.handle = None


def run_payload(payload, timeout=60, cancel=None):
    """No API keys or inherited app configuration are passed to the strategy process."""
    env = {k: v for k, v in os.environ.items() if k.upper() in
           {'SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP', 'PATH', 'COMSPEC', 'NUMBER_OF_PROCESSORS'}}
    env.update(OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1', MKL_NUM_THREADS='1')
    raw = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode('utf-8')
    if len(raw) > 32 * 1024 * 1024:
        raise ValueError('本次数据量超过32MB，请减少证券数量或日期范围。')
    if cancel and cancel.is_set():
        raise RuntimeError('用户已停止回测。')
    proc = subprocess.Popen([sys.executable, '-I', '-B', '-X', 'utf8', '-S', str(WEB/'script_worker.py')],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        cwd=WEB, env=env, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    job = None
    try:
        job = ProcessJob(proc)
        started = time.monotonic()
        pending = raw
        while True:
            if cancel and cancel.is_set():
                raise RuntimeError('用户已停止回测。')
            if time.monotonic() - started > timeout:
                raise TimeoutError(f'策略超过{timeout}秒执行时限，已终止。')
            try:
                out, err = proc.communicate(pending, timeout=.25)
                break
            except subprocess.TimeoutExpired:
                pending = None
        if len(out) > 16*1024*1024:
            raise ValueError('策略结果过大，请减少指标或交易次数。')
        if proc.returncode:
            raise RuntimeError('策略进程异常结束，可能触及内存或进程限制。')
        try:
            result = json.loads(out.decode('utf-8'))
        except (ValueError, UnicodeError):
            raise RuntimeError('策略未返回有效结果。') from None
        if not result.get('ok'):
            raise ValueError(result.get('error', '策略执行失败。'))
        return result['result']
    finally:
        if proc.poll() is None:
            proc.kill()
        if job:
            job.close()
        proc.communicate()


def run_script_backtest(params, center, cancel=None):
    p = validate_script(params)
    warnings = ['前复权价格下的研究模拟，未精确重演历史分红送转、税制、ST与IPO状态。',
                '当前股票目录存在幸存者偏差；无盘中流动性和部分成交模拟。']
    series, benchmark, assets = {}, [], []
    for i, code in enumerate(p['codes']):
        if cancel and cancel.is_set():
            raise RuntimeError('用户已停止回测。')
        one = {k: v for k, v in p.items() if k not in SCRIPT_KEYS}
        one.update(codes=[code], strategy='buy_hold')
        if i:
            one['benchmark'] = None
        bars, bm, data = load(center, one, warnings)
        series[code] = bars
        assets.append(data)
        if not i:
            benchmark = bm
    child_params = {k: v for k, v in p.items() if k not in SCRIPT_KEYS}
    result = run_payload(dict(params=child_params, series=series, benchmark=benchmark,
                              source=p['source'], warnings=list(dict.fromkeys(warnings))),
                         timeout=p['timeout_seconds'], cancel=cancel)
    result['data'] = dict(code=','.join(p['codes']), name=p['script_name'], source='local_parquet',
        price_mode='forward_adjusted', first_date=result['equity'][0]['date'],
        last_date=result['equity'][-1]['date'], requested_start=p['start'], requested_end=p['end'],
        assets=assets)
    result['strategy'] = dict(id='python', name=p['script_name'], parameters=child_params,
        source=p['source'], signal_timing='close', execution_timing='next_available_bar_open',
        execution_limit_seconds=p['timeout_seconds'])
    result['provenance'] = dict(implementer='DeepSeek candidates reviewed and integrated by Codex',
                                version='2.0-python-local', runtime='trusted local subprocess')
    return result
