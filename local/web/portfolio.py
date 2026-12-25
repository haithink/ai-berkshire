"""Local, read-only portfolio adapter. No credentials, caches, or external requests."""
from collections import Counter
from datetime import datetime, timedelta, timezone
import http.client
import json
import math
import re
from research import Issue


def dashboard():
    # A direct loopback connection never follows redirects or uses a configured proxy.
    conn = http.client.HTTPConnection('127.0.0.1', 8765, timeout=5)
    try:
        conn.request('GET', '/api/dashboard', headers={'Accept':'application/json'})
        response = conn.getresponse()
        if response.status != 200 or response.headers.get_content_type() != 'application/json':
            raise Issue('未能读取持仓快照，请检查本机持仓控制台的访问状态。')
        return json.loads(response.read(4_000_000))
    except (OSError, ValueError, http.client.HTTPException):
        raise Issue('持仓服务暂不可用，请检查本机 8765 端口的持仓控制台，再重新读取。')
    finally:
        conn.close()


def category(code, name):
    if re.fullmatch(r'(?:60[0135]|68[89]|00[0123]|30[01])\d{3}', code): return 'A 股个股'
    if not re.search(r'ETF|LOF|基金', name, re.I): return '其他证券'
    for pattern, label in [('债','债券基金'),('黄金','黄金'),('原油|油气|豆粕|大宗商品','商品及油气'),
                           ('纳指|纳斯达克|标普500|美股','美国指数'),('恒生|港股|香港','港股主题'),
                           ('日经|法国|印度|亚太|海外|德国|越南|日本|欧洲|全球','其他海外'),
                           ('沪深|红利|酒ETF|电力|养殖|创业板|有色金属|工程机械|医疗器械|科创|中证|上证','境内权益基金')]:
        if re.search(pattern, name): return label
    return '其他基金'


def extract(parts):
    # Only accept explicit per-share CNY bands in the report's strategy table.
    bands, headline = [], ''
    for part in parts:
        if not isinstance(part, list) or len(part)<2 or not isinstance(part[1],str): continue
        lines = part[1].splitlines()
        for i, line in enumerate(lines):
            if '一句话结论' in line and not headline:
                headline = next((l.strip().strip('*')[:200] for l in lines[i+1:i+5] if l.strip()), '')
            cells = [s.strip().replace('**','') for s in line.strip().strip('|').split('|')]
            if len(cells)!=3 or cells[0] not in ('激进型','稳健型','保守型'): continue
            hit = re.match(r'^(\d{1,6}(?:\.\d+)?)\s*[~～至—–-]\s*(\d{1,6}(?:\.\d+)?)\s*元\s*/\s*股', cells[2])
            if not hit: continue
            low, high = map(float, hit.groups())
            if 0 < low <= high and not any(b['name']==cells[0] for b in bands):
                bands.append(dict(name=cells[0],low=low,high=high,assumption=cells[2][:130],reason=cells[1][:180]))
    return dict(bands=bands, headline=headline)


def number(x):
    return x if type(x) in (float,int) and math.isfinite(x) else None


def build(data, db):
    if not data.get('snapshot'): raise Issue('尚无完整持仓快照。请等待持仓系统完成首次导出。')
    summary = data['summary']
    nav = number(summary.get('nav')) if summary.get('accounts_synchronous') else None
    groups = {}
    for p in data['positions']:
        groups.setdefault((p['market'],p['code']),[]).append(p)
    names = Counter(rows[0]['name'] for rows in groups.values())
    history = db('select id,created,code,name,mode from reports order by created desc,rowid desc',many=True)
    positions = []
    for (market,code), rows in groups.items():
        first = rows[0]
        name = first['name']
        def total(key):
            values = [number(p.get(key)) for p in rows]
            return round(sum(values),6) if None not in values else None
        q, cost, value = total('quantity'), total('cost'), total('market_value')
        if value is None or not q or q < 0: continue
        price = number(first.get('price')) if len(rows)==1 else value/q
        unit = number(first.get('cost_price')) if len(rows)==1 else None
        if unit is None and cost is not None: unit = cost/q
        reports = []
        for ident,created,rc,rn,mode in history:
            by_code = (rc or '').strip().upper()
            if by_code:
                if by_code not in {code,market+code,code+'.'+market}: continue
            elif not name or rn!=name or names[name]!=1: continue
            reports.append(dict(id=ident,created=created,mode=mode,match='代码' if by_code else '名称'))
        positions.append(dict(code=code, market=market, name=name, category=category(code,name),
                              quantity=q,cost=unit,basis=cost,price=price,value=value,pnl=total('pnl'),reports=reports))
    ts = data['snapshot']['ts']
    stamp = datetime.fromtimestamp(ts,timezone(timedelta(hours=8))).strftime('%Y-%m-%d %H:%M:%S')
    return dict(stamp=stamp,ts=ts,nav=nav if nav and nav>0 else None,
                cash=number(summary.get('cash')) if nav else None, pnl=number(summary.get('pnl')),
                value=number(summary.get('market_value')),positions=sorted(positions,key=lambda p:-p['value']))


def portfolio(db):
    try:
        return build(dashboard(),db)
    except (KeyError,TypeError,AttributeError,ValueError,OverflowError):
        raise Issue('持仓快照格式不完整，暂不能计算。请检查持仓控制台。')


def excerpt(db, ident):
    row = db('select data from reports where id=?',(ident,))
    if not row: raise Issue('未找到该研报，请重新读取。')
    report=json.loads(row[0])
    parts=report.get('parts',[])
    # Never treat role drafts or web excerpts as final trading bands.
    if report.get('quality'):
        result=extract(parts[:1])
        if report['quality']=='抽检打回':result['bands']=[]
        result['headline']=report['quality']+' · '+result['headline']
        return result
    return extract(parts)
