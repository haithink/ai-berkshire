"""Public A-share attachments. Resolve only against a local copy of the public directory."""
import json, re, threading, time, unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from decimal import Decimal as D
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from research import CODE, Issue, _qq_code, data, fmt, number, read

_DIRECTORY = 'https://www.cninfo.com.cn/new/data/szse_stock.json'
_dir_lock = threading.Lock()
_directory = {}
_dir_expiry = 0
_extra = {}
_extra_lock = threading.Lock()
_sources = ThreadPoolExecutor(8,thread_name_prefix='public-finance')


def norm(s):
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC',s)).upper()


def directory():
    global _directory, _dir_expiry
    with _dir_lock:
        if time.monotonic() < _dir_expiry: return _directory
        try:
            from local_evidence import names
            result=names()
            if result:
                _directory,_dir_expiry=result,time.monotonic()+300
                return _directory
        except Exception:pass
        try:
            stocks = json.loads(read(_DIRECTORY))['stockList']
            result = {r['code']:r['zwjc'] for r in stocks if r.get('category')=='A股'
                      and CODE.fullmatch(r['code']) and r.get('zwjc')}
            if not result: raise ValueError()
            _directory, _dir_expiry = result, time.monotonic()+21600
        except (OSError, ValueError, KeyError, TypeError):
            _dir_expiry = time.monotonic()+30
        return _directory


def resolve(text):
    if not isinstance(text,str) or len(text)>160: raise Issue('请缩短公司或候选栏。')
    tokens = [s.strip() for s in re.split(r'[,，、；;\n/|]+',text) if s.strip()]
    if not tokens: return {'items':[], 'missing':[], 'notice':''}
    names = directory()
    lookup = {}
    for code,name in names.items(): lookup.setdefault(norm(name),[]).append(code)
    found, missing = {}, []
    def match(token):
        t=norm(token).replace('(','').replace(')','')
        # Accept code, name + code, code + name, and standard exchange suffixes.
        m=re.fullmatch(r'(.*?)(?:(SH|SZ|BJ)\.?)?([0-9]{6})(?:\.?(SH|SZ|BJ))?(.*)',t)
        if m and CODE.fullmatch(m[3]):
            left,pre,code,post,right=m.groups()
            if any(prefix and prefix!=_qq_code(code)[:2].upper() for prefix in (pre,post)): return False
            if names and code not in names: return False
            label=left+right
            if label and (not names or norm(names[code])!=label): return False
        else:
            codes=lookup.get(t,[])
            if len(codes)!=1: return False
            code=codes[0]
        found[code]=names.get(code,'待核实')
        return True
    for token in tokens:
        if match(token): continue
        if len(token.split())>1 and not re.search(r'\d{6}',token):
            for part in token.split():
                if not match(part): missing.append(part)
        elif re.fullmatch(r'\d{6}(?:\s+\d{6})+',token):
            for part in token.split():
                if not match(part): missing.append(part)
        else: missing.append(token)
    return dict(items=[dict(code=c,name=n) for c,n in found.items()],missing=missing,
                notice='' if names else '巨潮名录暂不可用，请仅输入六位代码，提交时核实。')


def codes_for(text):
    result=resolve(text)
    if len(result['items'])>8: raise Issue('每次最多附加 8 家沪深北 A 股，请分批。')
    if result['missing'] or not result['items']:
        raise Issue(result['notice'] or '未能完整识别股票，请核对沪深北 A 股简称或六位代码，多家公司用逗号分隔，或取消附加。')
    return [s['code'] for s in result['items']]


def sina(url):
    r=Request(url,headers={'User-Agent':'Mozilla/5.0','Referer':'https://finance.sina.com.cn/'})
    with urlopen(r,timeout=7) as response: return response.read(2_000_000)


def sina_quote(code):
    sym=_qq_code(code)
    text=sina('https://hq.sinajs.cn/list='+sym).decode('gb18030')
    prefix,_,body=text.partition('="')
    if not prefix.endswith('hq_str_'+sym): return None
    fields=body.split(',')
    t=datetime.strptime(fields[30]+' '+fields[31],'%Y-%m-%d %H:%M:%S')
    return t,number(fields[3])


def sina_report(code):
    url='https://quotes.sina.cn/cn/api/openapi.php/CompanyFinanceService.getFinanceReport2022?paperCode='+_qq_code(code)+'&source=lrb&type=0&page=1&num=6'
    rows=json.loads(sina(url),parse_float=D)['result']['data']['report_list']
    return {k:{x['item_field']:number(x['item_value']) for x in r['data']}
            for k,r in rows.items() if r.get('rCurrency')=='CNY' and r.get('rType')=='合并期末'}


def pe_data(code):
    params=dict(reportName='RPT_VALUEANALYSIS_DET',columns='SECURITY_CODE,TRADE_DATE,PE_TTM,PB_MRQ,CLOSE_PRICE',
                filter=f'(SECURITY_CODE="{code}")',pageNumber=1,pageSize=1500,sortTypes=-1,
                sortColumns='TRADE_DATE',source='WEB',client='WEB')
    result=json.loads(read('https://datacenter-web.eastmoney.com/api/data/v1/get?'+urlencode(params)),parse_float=D)
    return {date.fromisoformat(r['TRADE_DATE'][:10]):number(r.get('PE_TTM')) for r in result['result']['data']
            if r.get('SECURITY_CODE')==code and r['TRADE_DATE'][:10]<=date.today().isoformat()}


def valuation(series,source='东方财富'):
    if not series: return '东方财富 PE-TTM：未取得估值序列，分位待核。'
    end=max(series); current=series[end]
    try: start=end.replace(year=end.year-5)
    except ValueError: start=end.replace(year=end.year-5,day=28)
    sample={t:v for t,v in series.items() if start<t<=end and v is not None and v>0}
    msg=f'{source} {end} · 滚动 PE（TTM）{fmt(current," 倍")}。'
    if (date.today()-end).days>7: msg+='估值数据较旧。'
    if current is None or current<=0: return msg+'当前 PE 缺失或非正，不计算分位。'
    if len(sample)<60: return msg+f'近五年仅 {len(sample)} 个正值样本，少于 60 个，不计算分位。'
    rank=D(sum(v<=current for v in sample.values()))*100/len(sample)
    return msg+f'近五年 PE 分位 {fmt(rank,"%")}（{min(sample)} 至 {end}，{len(sample)} 个有效交易日；正值中 ≤ 当期值的比例，含当期，非正值及缺失剔除）。'


def compare(label,a,b,unit='',scale=D(1)):
    if a is None or b is None: return label+'：缺少同口径数据，未核验。'
    text=f'{label} {fmt(a/scale,unit,4)} / {fmt(b/scale,unit,4)}'
    if a==0: return text+('，一致。' if b==0 else '，首值为零且不一致，待核。')
    pct=abs(a-b)*100/abs(a)
    return text+f'，偏差 {fmt(pct,"%")}' + ('，超过 1%，待核。' if pct>1 else '，在 1% 内。')


def quote_check(q,second):
    if not second or not q.get('asof'): return '行情双源：缺少腾讯或新浪报价，未核验。'
    t,b=second; a=q.get('price'); stamp=datetime.fromisoformat(q['asof'])
    note=f'腾讯 {stamp} / 新浪 {t}。'
    if not a or not b or min(a,b)<=0: return note+'报价无效，未核验。'
    if t.date()!=stamp.date() or abs((t-stamp).total_seconds())>120:
        return note+f'报价不同步（{a} / {b} 元），不判定一致。'
    return note+compare('股价',a,b,' 元')


def latest(code):
    try:
        from local_evidence import report_rows
        rows,_=report_rows(code)
        synced=rows[0].get('_requestedThrough','') if rows else ''
        if rows and synced!='未知' and synced and (date.today()-date.fromisoformat(synced)).days<=7 and (date.today()-date.fromisoformat(rows[0]['REPORT_DATE'])).days<=200:
            return rows[0]
    except Exception:pass
    rows=data(code,'MAINFINADATA',annual=False)
    return next((r for r in rows if r.get('NOTICE_DATE') and r['NOTICE_DATE'][:10]<=date.today().isoformat()),None)

def local_history(code):
    try:
        from local_evidence import history
        rows=history(code)
        if rows and (date.today()-max(rows)).days<=7:return rows
    except Exception:pass
    return None


def extras(code):
    with _extra_lock:
        item=_extra.get(code)
        if item and time.monotonic()-item[0]<60: return item[1]
    history=local_history(code)
    jobs=[_sources.submit(fn,code) for fn in (latest,sina_report,(lambda _:history) if history else pe_data,sina_quote)]
    values=[]
    for result in jobs:
        try: values.append(result.result())
        except Exception: values.append(None)  # Each missing source is disclosed below.
    if values[0] and values[0].get('_source')=='理杏仁本地库' and values[1] and max(values[1])>values[0]['REPORT_DATE'].replace('-',''):
        try:
            online=data(code,'MAINFINADATA',annual=False)
            newer=next((r for r in online if r.get('NOTICE_DATE') and r['NOTICE_DATE'][:10]<=date.today().isoformat()
                        and r['REPORT_DATE'][:10]>values[0]['REPORT_DATE'][:10]),None)
            if newer:values[0]=newer
        except Exception:pass
    values.append(datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
    with _extra_lock:
        if len(_extra)>=64: _extra.pop(next(iter(_extra)))
        _extra[code]=(time.monotonic(),values)
    return values


def period_info(r,alternate):
    if not r: return ['最新定期报告：东方财富未返回已披露数据，财务双源未核验。']
    end=r['REPORT_DATE'][:10]; key=end.replace('-',''); ref=(alternate or {}).get(key,{})
    def value(k): return number(r.get(k))
    def yi(k): return fmt(value(k)/D('1e8'),' 亿') if value(k)!=None else '—'
    bank=r.get('ORG_TYPE')=='银行'
    source=r.get('_source','东方财富')
    out=[f"最新可得定期报告 · {end} {r['REPORT_TYPE']}，公告 {r['NOTICE_DATE'][:10]}（{source}，年初至期末累计，非单季）",
         f"营收 {yi('TOTALOPERATEREVE')}（同比 {fmt(value('TOTALOPERATEREVETZ'),'%')}），归母 {yi('PARENTNETPROFIT')}（同比 {fmt(value('PARENTNETPROFITTZ'),'%')}），扣非归母 {yi('KCFJCXSYJLR')}，经营现金流 {yi('NETCASH_OPERATE_PK')}。",
         f"基本 EPS {fmt(value('EPSJB'),' 元')}，加权 ROE {fmt(value('ROEJQ'),'%')}，毛利率 {fmt(value('XSMLL'),'%')}，资产负债率 {fmt(value('ZCFZL'),'%')}。"]
    if r.get('_source')=='理杏仁本地库':
        out.append('本地财报同步时间 '+r.get('_downloadedAt','未知')+'，下载请求截止 '+r.get('_requestedThrough','未知')+'。')
    if bank: out.append('银行不适用一般制造业的毛利率、杠杆与经营现金流筛选规则。')
    if (date.today()-date.fromisoformat(end)).days>200: out.append('定期报告较旧，请核对最新披露。')
    if not ref: out.append('新浪无同一期合并人民币报表，财务双源未核验。')
    else:
        out += [f'同报告期核对 · {source} / 新浪（按前者为基准）',
                compare('营业收入' if bank else '营业总收入',value('TOTALOPERATEREVE'),ref.get('BIZINCO' if bank else 'BIZTOTINCO'),' 亿',D('1e8')),
                compare('归母净利润',value('PARENTNETPROFIT'),ref.get('PARENETP',ref.get('NETPARECOMPPROF')),' 亿',D('1e8'))]
    if alternate and max(alternate)>key: out.append('新浪另有更新报告期，'+source+'数据可能滞后，请核对原公告。')
    return out


def attachment(s):
    code=s['code']; q=s.get('quote') or {}; rows=s.get('rows',[])[:5]
    r,alternate,pe,other,now=extras(code)
    out=['公开数据取数时间 '+now+' · 人民币。行情、估值与财报各有独立截止日。']
    if q.get('asof') and (date.today()-date.fromisoformat(q['asof'][:10])).days>3: out.append('行情数据较旧，请核对最近交易日期。')
    if q and q.get('price') and q['price']>0:
        out.append(f"腾讯行情 {q['asof']} · 股价 {fmt(q['price'],' 元')}，涨跌 {fmt(q.get('change_pct'),'%')}，市值 {fmt(q.get('market_cap'),' 亿元')}，PB {fmt(q.get('pb'),' 倍')}。")
    else: out.append('腾讯行情暂缺或报价不可用。')
    local=bool(r and r.get('_source')=='理杏仁本地库')
    local_pe=local_history(code)
    pe_source='理杏仁本地库' if local_pe is not None and pe==local_pe else '东方财富'
    out.extend([valuation(pe,pe_source),quote_check(q,other)])
    out.extend(period_info(r,alternate))
    if rows:
        out += [f"近五年财务指标 · {s.get('annualSource','东方财富')}年报（取数 {s.get('annualCached') or s.get('fetched','时间未知')}）",
                '| 年度 | 营收/亿 | 归母/亿 | EPS/元 | ROE/% | 毛利率/% | 负债率/% | 经营现金流/亿 |',
                '|---|---:|---:|---:|---:|---:|---:|---:|']
        for row in rows:
            out.append('| '+str(row['year'])+' | '+' | '.join(fmt(row.get(k)) for k in ('revenue','profit','eps','roe','gross','debt','ocf'))+' |')
        if len(rows)<5 or rows[0]['year']-rows[-1]['year']!=4: out.append('年报不足连续五期，仅展示已取得的年度。')
    else: out.append('未取得年报序列。')
    if s.get('cached') or s.get('annualCached'): out.append('使用了本地历史缓存，请核对取数时间。')
    if local or s.get('annualSource')=='理杏仁本地库':
        out.append('本地数据只读命中，金额、比率、同比和历史分位已在本机计算。缺失值保留待核，最新行情及重大公告另行联网核实。')
    out.append('不同平台可能转录同一公告，交叉比对不是独立审计。请以原始披露为准。')
    return [s['name']+' '+code+' · 行情与财务数据','\n'.join(out)]
