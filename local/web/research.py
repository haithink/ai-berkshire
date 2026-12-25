"""Public A-share data and deterministic report calculations (no model calls)."""
import json, re, sys, urllib.request, urllib.parse
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from decimal import Decimal as D
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))
from ashare_data import _qq_code as _mainland_symbol, _parse_qq_quote
def _qq_code(code):return 'bj'+code if code.startswith('920') else _mainland_symbol(code)
from financial_rigor import exact

MODES = {'overview':'综合速览','finance':'财报解读','quality':'质量筛选'}
DATA_POLICY=1
BASE = 'https://datacenter.eastmoney.com/securities/api/data/get?'
CODE = re.compile(r'(?:60[0135]|68[89]|00[0123]|30[012]|920)[0-9]{3}')
class Issue(Exception): pass

def read(url):
    req = urllib.request.Request(url, headers={'User-Agent':'Mozilla/5.0'})
    with urllib.request.urlopen(req,timeout=9) as r: return r.read(4000000)

def search(text):
    if not re.fullmatch(r'[\u3400-\u9fffA-Za-z0-9*]{1,18}',text): raise Issue('请输入沪深北 A 股的六位代码或股票简称。')
    raw = read('https://smartbox.gtimg.cn/s3/?v=2&q='+urllib.parse.quote(text)+'&t=gp').decode('ascii')
    out = []
    for item in raw.partition('="')[2].split('"')[0].split('^'):
        a = item.split('~')
        if len(a)>=5 and a[4]=='GP-A' and CODE.fullmatch(a[1]):
            out.append({'code':a[1],'name':json.loads('"'+a[2]+'"')})
    return out[:8]

def data(code,kind,annual=True):
    symbol = code + '.' + _qq_code(code)[:2].upper()
    opts = dict(type='RPT_F10_FINANCE_'+kind,sty='ALL',filter=f'(SECUCODE="{symbol}")'+('(REPORT_TYPE="年报")' if annual else ''),p=1,ps=10 if annual else 8,sr=-1,st='REPORT_DATE',source='HSF10',client='PC')
    payload=json.loads(read(BASE+urllib.parse.urlencode(opts)),parse_float=D)
    return [a for a in (payload.get('result') or {}).get('data',[]) if a.get('SECUCODE')==symbol and (not annual or a.get('REPORT_TYPE')=='年报') and a.get('CURRENCY','CNY')=='CNY']

def quotes(code):
    raw=read('https://qt.gtimg.cn/q='+_qq_code(code)).decode('gb18030')
    d=_parse_qq_quote(raw)
    if d.get('code')!=code: return {}
    fields = raw.split('"')[1].split('~')
    t=fields[30]
    return dict(name=d['name'], asof=datetime.strptime(t,'%Y%m%d%H%M%S').strftime('%Y-%m-%d %H:%M:%S'),
                **{k:number(d[k]) for k in ('price','prev_close','change_pct','change_amt','pe','pb','market_cap')})

def chart(code):
    symbol=_qq_code(code)
    obj=json.loads(read('https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param='+symbol+',day,,,260,qfq'))['data'][symbol]
    return [[v[0],float(v[2])] for v in obj.get('qfqday') or obj.get('day',[]) if re.fullmatch(r'\d{4}-\d\d-\d\d',v[0])]

def number(n):
    try:
        v=exact(n)
        return v if v.is_finite() else None
    except ArithmeticError: return None

def fmt(v,unit='',digits=2): return '数据不足' if v is None else f'{v:,.{digits}f}'+unit

def fetch(code):
    def safe(fn,default):
        try: return fn()
        except Exception: return default
    def archived():
        try:
            from local_evidence import annual
            rows,org=annual(code)
            today=datetime.now().date()
            expected=today.year-(2 if today.month<=4 else 1)
            return (rows,org) if len(rows)>=5 and rows[0]['year']>=expected and all(
                all(r.get(k) is not None for k in ('revenue','profit','eps','ocf')) for r in rows[:5]) else ([], '')
        except Exception:return [],''
    local_rows,local_org=archived()
    jobs=[(lambda:quotes(code),{}),(lambda:chart(code),[])]
    if not local_rows:jobs.extend([(lambda:data(code,'MAINFINADATA'),[]),(lambda:data(code,'GCASHFLOW'),[])])
    with ThreadPoolExecutor(4) as pool:
        fs=[pool.submit(safe,fn,default) for fn,default in jobs]
        if local_rows:
            q,points=[f.result() for f in fs]
            if not q:raise Issue('实时行情暂不可用，请稍后重试。')
            return dict(dataPolicy=DATA_POLICY,code=code,name=q['name'],market=_qq_code(code)[:2].upper(),org=local_org,
                quote=q,points=points,rows=local_rows,checks=checks(local_rows,local_org),
                annualSource='理杏仁本地库',fetched=datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
        q,points,main,cash=[f.result() for f in fs]
    if not main and not q: raise Issue('未获取到这只股票。请检查六位沪深北 A 股代码，或稍后重试。')
    flows={x['REPORT_DATE']:x for x in cash}
    rows=[]
    for r in main:
        cf=flows.get(r['REPORT_DATE'],{})
        row={'year':int(r['REPORT_DATE'][:4])}
        for k,src in dict(revenue='TOTALOPERATEREVE',profit='PARENTNETPROFIT',revYoY='TOTALOPERATEREVETZ',profitYoY='PARENTNETPROFITTZ',roe='ROEJQ',gross='XSMLL',net='XSJLL',eps='EPSJB',debt='ZCFZL',cover='INTEREST_COVERAGE_RATIO',shares='TOTAL_SHARE',cashRatio='NCO_NETPROFIT').items():
            row[k]=number(r.get(src))
        row['ocf']=number(cf.get('NETCASH_OPERATE',r.get('NETCASH_OPERATE_PK')))
        capex=number(cf.get('CONSTRUCT_LONG_ASSET'))
        row['fcf']=row['ocf']-capex if None not in (capex,row['ocf']) else None
        for k in ('revenue','profit','ocf','fcf'):
            if row[k] is not None: row[k]/=D('1e8')
        rows.append(row)
    name=q.get('name') or main[0]['SECURITY_NAME_ABBR']
    org=main[0].get('ORG_TYPE','') if rows else ''
    return dict(dataPolicy=DATA_POLICY,code=code,name=name,market=_qq_code(code)[:2].upper(),org=org,quote=q,points=points,rows=rows,checks=checks(rows,org),fetched=datetime.now().strftime('%Y-%m-%d %H:%M:%S'))

def checks(rows,org):
    def full(n): return len(rows)>=n and all(rows[i]['year']==rows[0]['year']-i for i in range(n))
    def avg(k,n):
        values=[r[k] for r in rows[:n]]
        if full(n) and None not in values: return sum(values)/n
    fcf=avg('fcf',5)
    growth=(rows[0]['shares']/rows[5]['shares']-1)*100 if full(6) and rows[5]['shares'] and rows[0]['shares'] else None
    financial=any(x in org for x in ('银行','保险','证券','金融'))
    rules=[('10 年平均 ROE',avg('roe',10),8,'%'),('5 年累计自由现金流',fcf*5 if fcf is not None and not financial else None,0,' 亿元'),('利息覆盖倍数',rows[0]['cover'] if rows and not financial else None,2,' 倍'),('5 年平均毛利率',avg('gross',5),15,'%'),('5 年平均经营现金流 / 净利润',avg('cashRatio',5) if not financial else None,D('0.7'),' 倍'),('10 年平均净利率',avg('net',10),5,'%'),('5 年总股本增幅',growth,20,'%')]
    out=[]
    for i,(name,val,limit,unit) in enumerate(rules):
        state='待核实' if val is None else ('关注' if (val>limit if i==6 else val<limit) else '达标')
        if financial and i in (1,2,4): state='不适用'
        out.append(dict(name=name,value=fmt(val,unit),threshold=('≤' if i==6 else '≥')+str(limit)+unit,state=state))
    return out

def sections(s,mode):
    if not s['rows']: raise Issue('缺少年报，暂不能生成报告。请刷新数据再试。')
    r=s['rows'][0]; q=s['quote']; year=r['year']
    def line(k,u='%'): return fmt(r[k],u)
    def delta(k): return '同比'+line(k) if r[k]!=None else '同比数据不足'
    perf=f"{year} 年营业总收入 {line('revenue',' 亿元')}，{delta('revYoY')}；归母净利润 {line('profit',' 亿元')}，{delta('profitYoY')}。"
    if None not in (r['profitYoY'],r['revYoY']):
        gap=r['profitYoY']-r['revYoY']
        perf+=f"归母利润增速较营收增速{'高' if gap>=0 else '低'} {abs(gap):.2f} 个百分点。"
    quality=f"加权 ROE {line('roe')}，销售毛利率 {line('gross')}，销售净利率 {line('net')}，资产负债率 {line('debt')}。"
    cash=f"经营现金流净额 {line('ocf',' 亿元')}；扣除购建长期资产支付的现金后，自由现金流估算为 {line('fcf',' 亿元')}。经营现金流净额与合并净利润之比为 {line('cashRatio',' 倍')}。"
    if r['cashRatio'] is not None and r['cashRatio']<1: cash+='建议核查存货、应收和预收款项的变化，区分结算时点与持续性回款压力。'
    if any(x in s['org'] for x in ('银行','保险','证券','金融')): cash='金融企业的现金流结构特殊，不适合按一般企业的自由现金流规则判断。请核查监管指标和资产质量。'
    notes='仅采用年度口径，未纳入最新季报或公告。数据来源为'+s.get('annualSource','东方财富')+'，未用公司原始年报独立复核。'
    if mode=='quality':
        hits=[a['name'] for a in s['checks'] if a['state']=='关注']; passed=sum(c['state']=='达标' for c in s['checks'])
        return [['筛选概览',f'{passed} 项达标，{len(hits)} 项需关注，{7-passed-len(hits)} 项待核实或不适用。'+('重点复查：'+'、'.join(hits)+'。' if hits else '当前可计算项未触发关注阈值，不能据此推断公司优质。')],['七项指标','\n'.join(f"{c['state']} · {c['name']}：{c['value']}（参考 {c['threshold']}）" for c in s['checks'])],['判断边界','股本变化未剔除并购或送转，经营现金流比率受亏损影响；需人工检查战略投入期、主动低利润率和高周转模式的豁免条件。'+notes]]
    if mode=='finance':
        years='\n'.join(f"{a['year']} 年　{fmt(a['revenue'])} / {fmt(a['profit'])} / {fmt(a['ocf'])} / {fmt(a['fcf'])}" for a in s['rows'][:5])
        return [['收入与利润',perf],['盈利与杠杆',quality],['利润的现金含量',cash],['历年对照','营收 / 归母净利润 / 经营现金流 / 估算自由现金流（亿元）\n'+years],['待核实事项','对照年报核查非经常性损益、费用率及营运资本变化。'+notes]]
    val=f"行情时间 {q['asof']}，股价 {fmt(q['price'],' 元')}，总市值 {fmt(q['market_cap'],' 亿元')}，行情市盈率 {fmt(q['pe'],' 倍')}，市净率 {fmt(q['pb'],' 倍')}。" if q else '暂无行情，未作估值比较。'
    return [['经营概况',perf],['盈利质量',quality+cash],['估值快照',val+'不同报告期和市盈率口径不可直接混用。'],['后续研究','结合主营业务拆分、行业竞争和公司公告判断利润变化能否持续。'+notes]]

def task(s,mode):
    # No stock identity, price series, absolute amounts, user notes or files leave the machine.
    focus={'quality':'从指标弱项和潜在豁免条件入手，不能把筛选结果当成投资结论。','finance':'比较收入与利润增速，关注现金回收和负债变化。','overview':'概括盈利能力和趋势，给出一个相反解释及其验证方式。'}[mode]
    lines=[]
    for i,r in enumerate(s['rows'][:3]):
        lines.append(f"第{i+1}个年度（由新至旧）："+'，'.join(label+fmt(r[k],u,1) for label,k,u in [('营收同比','revYoY','%'),('归母利润同比','profitYoY','%'),('加权ROE','roe','%'),('净利率','net','%'),('资产负债率','debt','%'),('经营现金流/净利润','cashRatio','倍')]))
    if mode=='quality': lines.append('初筛：'+'；'.join(c['name']+' '+c['state'] for c in s['checks']))
    return '对下列已匿名化的年度财务摘要做'+MODES[mode]+'。'+focus+'仅据所列数据，用中文纯文本分三段给出观察、风险和核查清单，区分事实与假设。不猜公司，不编造原因，不给买卖建议，限450字。\n'+'\n'.join(lines)
