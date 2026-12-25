"""Python client and CLI for the local programmable backtest service (no model calls)."""
import argparse
import json
from pathlib import Path
import time
from urllib.request import Request, build_opener, ProxyHandler

BASE='http://127.0.0.1:18761'


def _request(path, body=None):
    headers={'Accept':'application/json'}
    if body is not None:
        init=_request('/api/init')
        headers.update({'Content-Type':'application/json','Origin':BASE,'X-Workspace':init['key']})
    req=Request(BASE+path,data=None if body is None else json.dumps(body,ensure_ascii=False).encode('utf-8'),headers=headers)
    try:
        with build_opener(ProxyHandler({})).open(req,timeout=30) as response:
            return json.load(response)
    except Exception as exc:
        from urllib.error import HTTPError
        if isinstance(exc,HTTPError):
            try:message=json.load(exc).get('error','本地服务拒绝请求。')
            except ValueError:message='本地服务拒绝请求。'
            raise RuntimeError(message) from None
        raise RuntimeError('无法连接本地AI Berkshire服务。') from None


def run_file(strategy_file, *, codes, start, end, initial_cash=100000,
             benchmark='000300', timeout_seconds=60, **fees):
    """Submit a trusted local .py strategy, wait, and return its full result dictionary."""
    path=Path(strategy_file)
    if path.stat().st_size>256000:
        raise ValueError('策略文件过大。')
    body=dict(codes=codes,start=start,end=end,initial_cash=initial_cash,benchmark=benchmark,
              timeout_seconds=timeout_seconds,strategy='python',script_name=path.stem[:80],
              source=path.read_text('utf-8-sig'),**fees)
    job_id=_request('/api/backtest/run',body)['id']
    deadline=time.monotonic()+timeout_seconds+90
    while time.monotonic()<deadline:
        status=_request('/api/backtest/status?id='+job_id)
        if status['status']=='done':return _request('/api/backtest/result?id='+job_id)
        if status['status']=='failed':raise RuntimeError(status.get('error','回测失败。'))
        time.sleep(.5)
    raise TimeoutError('等待本地服务超时，请在网页历史记录查看任务 '+job_id)


def main():
    cli=argparse.ArgumentParser(description='调用本地服务执行Python策略，不访问模型。')
    cli.add_argument('strategy_file')
    cli.add_argument('--codes',required=True,help='逗号分隔的六位A股代码')
    cli.add_argument('--start',required=True)
    cli.add_argument('--end',required=True)
    cli.add_argument('--cash',type=float,default=100000)
    cli.add_argument('--benchmark',default='000300')
    cli.add_argument('--output',help='可选完整结果JSON路径')
    args=cli.parse_args()
    result=run_file(args.strategy_file,codes=args.codes.split(','),start=args.start,end=args.end,
                    initial_cash=args.cash,benchmark=args.benchmark)
    if args.output:Path(args.output).write_text(json.dumps(result,ensure_ascii=False,allow_nan=False,indent=2),'utf-8')
    print(json.dumps(result['summary'],ensure_ascii=False,allow_nan=False,indent=2))


if __name__=='__main__':main()
