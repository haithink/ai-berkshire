"""Current local valuation supplement. No external IO, trades, model calls or report writes."""
from datetime import date, datetime, timedelta
from decimal import Decimal as D, ROUND_HALF_UP
from statistics import median
from functools import lru_cache
import json,re,threading
import lxr_api as api
from research import Issue

VERSION='1.0'
LOCK=threading.RLock()
FAMILIES={'银行':'bank','石油石化':'energy','煤炭':'energy','有色金属':'metal',
          '建筑装饰':'build','家用电器':'home','电力设备':'growth','基础化工':'chemical'}
METHODS={'bank':'银行 · PB–ROE 与股息折现','energy':'能源 · 周期盈利与股息率',
         'metal':'有色金属 · 跨周期盈利','build':'建筑 · 账面价值折价与股息率',
         'farm':'养殖 · 周期市净率','home':'家电 · 正常化盈利与现金流',
         'growth':'电力设备 · 现金流折现与盈利','chemical':'化工 · 周期盈利与现金流'}
RISKS={'bank':'不良率上升、资本补充或派息政策改变时重估。',
       'energy':'油煤价格中枢、储量或资本开支变化会改变盈利与分红能力。',
       'metal':'金属价格、品位和新矿投产会改变盈利。缺少矿山储量与开采成本，未计算资源净值。',
       'chemical':'价差、产能利用率或扩产资本支出变化时重算。',
       'growth':'订单延期、利润率下滑或应收回款放慢会压低现金流。',
       'build':'应收款、合同资产减值或分红削减会使账面折价假设失效。',
       'home':'销量、毛利率或回款持续恶化时，历史盈利可能高估未来。',
       'farm':'猪价、饲料成本与疫病会改变周期底部，账面价值并非保底价格。'}
class Gap(Exception):pass

def dec(v):
    if isinstance(v,bool) or not isinstance(v,(int,float,D)):return None
    n=D(str(v))
    return n if n.is_finite() else None

def get(row,key):
    v=row.get('q')
    for part in key.split('.')+['t']:
        if not isinstance(v,dict):return None
        v=v.get(part)
    return dec(v)

def fmt(v,d=2):
    return '—' if v is None else format(v,f'.{d}f')
def rounded(v,d=2):
    return None if v is None else v.quantize(D(1).scaleb(-d),rounding=ROUND_HALF_UP)
def pos(v):return v is not None and v>0
def per(v):return '—' if v is None else fmt(v*100)+'%'
def bounds(samples):
    if len(samples)<240:raise Gap('历史有效倍数不足 240 个交易日，暂停用分位数定价。')
    s=sorted(samples)
    def q(f):
        ix=(len(s)-1)*D(f)
        i=int(ix)
        return s[i]+(s[i+1]-s[i])*(ix-i)
    return [q('0.25'),q('0.5'),q('0.75')]

def dcf(c,g,r,t):
    if r<=t or c<=0:raise Gap('折现率或现金流无效。')
    return sum(c*((1+g)/(1+r))**i for i in range(1,6))+c*((1+g)/(1+r))**5*(1+t)/(r-t)

def dividend(rows,year):
    vals=[dec(r.get('dividend')) for _,r in rows if r.get('status')=='implemented'
          and str(r.get('fsEndDate',''))[:4]==str(year) and r.get('currency','CNY')=='CNY']
    return sum(vals) if vals and None not in vals else None

def load(center,kind,code,today,limit):
    path=center.parquet/kind/(code+'.parquet')
    if not path.is_file():return []
    if path.is_symlink() or path.parent.is_symlink() or path.parent.is_junction():raise Gap('本地数据路径异常。')
    with center.disk:
        rows=center.sql().execute("""select day,body from read_parquet(?) where day<=?
             order by day desc,pos limit ?""",[str(path),today,limit]).fetchall()
    result=[]
    for day,raw in rows:
        r=json.loads(raw,parse_float=D)
        if kind!='industries':
            if r.get('stockCode',code)!=code or r.get('currency','CNY')!='CNY':raise Gap('数据币种或股票代码不匹配。')
            if api.data_day(r.get('date') or r.get('declarationDate'))!=day:raise Gap('数据日期异常。')
            if kind in ('fs','fs-core') and not r.get('reportDate'):continue
            if any(r.get(k) and api.data_day(r[k])>today for k in ('reportDate','declarationDate','paymentDate')):continue
        result.append((day,r))
    return result

KINDS=('fs','fs-core','fundamental','value-core','equity-change','industries','dividend')
def dataset(center,code,today):
    center.check()
    stamps=[]
    for k in KINDS:
        path=center.parquet/k/(code+'.parquet')
        stamps.append(path.stat().st_mtime_ns if path.is_file() else 0)
    with LOCK:return cached(center,code,today,tuple(stamps))

@lru_cache(maxsize=64)
def cached(center,code,today,stamps):
    def read(k,limit):return load(center,k,code,today,limit)
    industries=read('industries',50)
    if not industries:raise Gap('本地缺少行业分类。')
    names=[r.get('name') for day,r in industries if day==industries[0][0] and r.get('source')=='sw_2021']
    family='farm' if '生猪养殖' in names else next((FAMILIES[n] for n in names if n in FAMILIES),None)
    if not family:raise Gap('该行业暂无适用模型，保留人工估值。')
    bank=family=='bank'
    fs=read('fs-core' if bank else 'fs',32)
    hist=read('value-core' if bank else 'fundamental',1400)
    eq=read('equity-change',16)
    if not fs or not hist or not eq:raise Gap('本地缺少已披露财报、股本或历史估值。')
    if len(set(day for day,_ in fs))!=len(fs):raise Gap('同一报告期存在多个版本，需先核对。')
    end=date.fromisoformat(hist[0][0])
    start=end.replace(year=end.year-5,day=28 if (end.month,end.day)==(2,29) else end.day)
    keys=('sp','pe_ttm','pb','dyr')
    values=[(day,*(dec(r.get(key)) for key in keys)) for day,r in hist if day>str(start)]
    if len({v[0] for v in values})!=len(values):raise Gap('交易日重复，暂停比较。')
    return family,fs,values,eq,read('dividend',60),industries[0][0]

def metrics(hist,price):
    asof,close,pe,pb,_=hist[0]
    if not pos(close) or not pos(price):raise Gap('缺少有效价格。')
    out={}
    for key,ref,col in [('pe',pe,2),('pb',pb,3)]:
        v=ref*price/close if ref is not None else None
        arr=[r[col] for r in hist if pos(r[col])]
        rank=100*D(sum(x<=v for x in arr))/len(arr) if pos(v) and len(arr)>=240 else None
        out[key]=dict(value=rounded(v,3),rank=rounded(rank,1),n=len(arr),
                      median=rounded(median(arr),3) if arr else None)
    return out

def scenario(family,fs,hist,eq,div,v):
    end=fs[0][0]
    book=fs[0][1]
    by=dict(fs)
    year=int(end[:4]) if end.endswith('12-31') else int(end[:4])-1
    years=[by.get(f'{y}-12-31') for y in range(year,year-5,-1)]
    if any(r is None for r in years):raise Gap('缺少连续五个完整年度财报。')
    count=dec(eq[0][1].get('capitalization'))
    if not pos(count):raise Gap('缺少有效在外股本。')
    def profit(r):return get(r,'ps.npatshaoehopc')
    earn=[profit(r) for r in years]
    if None in earn:raise Gap('五年归母净利润不完整。')
    eps=[x/count for x in earn]
    prev=by.get(str(year)+end[4:]) if not end.endswith('12-31') else None
    ttm=eps[0] if end.endswith('12-31') else None
    if prev and profit(prev)!=None and profit(book)!=None:ttm=(profit(book)+earn[0]-profit(prev))/count
    equity=get(book,'bs.tetoshopc')
    if not pos(equity):raise Gap('缺少正的归母净资产。')
    bps=equity/count
    cash=[]
    for r in years:
        oc,cap=get(r,'cfs.ncffoa'),get(r,'cfs.cpfpfiaolta')
        if oc is not None and cap is not None and cap>=0:cash.append((oc-cap)/count)
    fcf=median(cash) if len(cash)==5 else None
    dps=dividend(div,year)
    inputs=v['inputs']; notes=v['warnings']; calc=v['calc']
    inputs.extend([f'总股本 {fmt(count/D("1e8"),4)} 亿股（{eq[0][0]}）。每股盈利按归母利润除以最新股本重算，未扣优先股股息。',
        f'{year} 至 {year-4} 年每股盈利（从近到远）为 '+ ' / '.join(fmt(x,3) for x in eps)+f' 元，近四季合计 {fmt(ttm,3)} 元。',
        f'每股归母净资产 {fmt(bps,3)} 元。{year} 年度已实施分红合计 {fmt(dps,3)} 元/股（税前，按归属年度）。'])
    if not pos(ttm):notes.append('滚动盈利为负或缺失，不能依靠 PE 确认低估。')
    if family!='bank':
        inputs.append(f'近五年每股现金流中位数 {fmt(fcf,3)} 元，按经营现金流净额减购建长期资产支出，再除最新股本。未调整净借款和少数股东。')
    def multiples(key,cap=None):
        col=2 if key=='pe' else 3
        seq=[h[col] for h in hist if pos(h[col])]
        q=bounds(seq)
        calc.append(f'历史正 {key.upper()} 的 25%、50%、75% 分位为 '+ ' / '.join(fmt(x,3) for x in q)+' 倍。')
        if cap:
            calc.append('模型倍数上限依次为 '+' / '.join(map(str,cap))+' 倍。')
            q=[min(a,D(b)) for a,b in zip(q,cap)]
        return q
    def triple(vals):return ' / '.join(fmt(x) for x in vals)
    def blend(a,b,w,label1,label2):
        calc.append(f'{label1} {triple(a)} 元，占 {per(w)}。{label2} {triple(b)} 元，占 {per(1-w)}。')
        if max(a[1],b[1])>min(a[1],b[1])*D('1.6'):notes.append('两种方法的中性值相差超过较低值的 60%，仅看情景。')
        return [x*w+y*(1-w) for x,y in zip(a,b)]
    def yield_prices():
        if not pos(dps):raise Gap('未取得完整年度正分红，无法按股息率估算。')
        ys=bounds([h[4] for h in hist if pos(h[4])])
        rates=[max(y,D('0.025')) for y in reversed(ys)]
        calc.append('年度每股分红 ÷ 历史正股息率的 75%、50%、25% 分位，最低取 2.5%。实际采用 '+' / '.join(map(per,rates))+'。')
        return [dps/y for y in rates]
    if family=='bank':
        npl,cover,capital,roe,shares=[get(book,'m.'+k) for k in ('npl_tlaatc_r','llr_npl_r','ct1car','wroe','tsc')]
        if not all(map(pos,[npl,cover,capital,roe,shares,dps])):raise Gap('缺少银行资产质量、资本、权益回报或分红，无法可靠估算。')
        ann=roe*12/int(end[5:7])
        prior=get(years[0],'m.wroe')
        inputs.append('按归母净资产近似计量，未单独扣除优先股及永续资本，可能高估普通股价值。')
        if not pos(prior):raise Gap('缺少完整年度加权 ROE。')
        inputs.append(f'年化加权 ROE 近似 {per(ann)}，上年 {per(prior)}。不良率 {per(npl)}，拨备覆盖率 {per(cover)}，核心一级资本充足率 {per(capital)}。')
        if abs(count/shares-1)>D('.05'):notes.append('最新股本与财报期末相差超过 5%，转股等新增权益尚未纳入，暂停边际排名。')
        if npl>D('.015') or cover<2 or capital<D('.10'):notes.append('不良率超过 1.5%、拨备覆盖低于 200% 或核心一级资本低于 10%，需要复查资产质量。')
        ro=min(ann,prior,D('.15'))
        # Five explicit years. Do not capitalize today's excess ROE in perpetuity.
        rates=[D('.13'),D('.11'),D('.095')]
        ros=[max(D('.01'),ro-D('.02')),ro,ro+D('.01')]
        base_eps=get(years[0],'ps.beps')
        if not pos(base_eps) or not 0<dps/base_eps<1:raise Gap('普通股派息率不适用于股息折现。')
        payout=dps/base_eps
        exit_pb=multiples('pb')
        ddm=[]
        for roe,r,m in zip(ros,rates,exit_pb):
            equity=bps
            pv=D(0)
            for i in range(1,6):
                profit_i=equity*roe
                pv+=profit_i*payout/(1+r)**i
                equity+=profit_i*(1-payout)
            ddm.append(pv+equity*m/(1+r)**5)
        calc.extend(['ROE 取年化值、上年值和 15% 的最低值，再分别减 2、加 0、加 1 个百分点。情景 ROE 为 '+' / '.join(map(per,ros))+'。',
          f'上年基本 EPS {fmt(base_eps)} 元，派息率按已实施股息 ÷ 基本 EPS 估算为 {per(payout)}。资本成本分别为 13% / 11% / 9.5%。',
          '每年利润 = 期初每股净资产 × 情景 ROE，按派息率分红，余下利润并入净资产。逐年折现五年股息及按历史 PB 分位估算的第五年末股价。'])
        return ddm
    if family in ('build','farm'):
        q=multiples('pb')
        ratios=[D(x) for x in (('.65','.8','.95') if family=='build' else ('.6','.8','1'))]
        asset=[bps*a*b for a,b in zip(q,ratios)]
        calc.append('每股归母净资产 × 历史 PB × 账面价值保留比例 '+' / '.join(map(per,ratios))+'，取值为模型假设。')
        if family=='farm':
            notes.append('生猪价格与完全成本尚未核实，PB 仅用于周期压力测算。')
            calc.append(f'含亏损年的五年平均每股盈利 {fmt(sum(eps)/5)} 元。')
            return asset
        if not pos(fcf):notes.append('五年现金流中位数非正，应核对应收款回收和资本开支。')
        calc.append('账面价值含可能的永续资本，普通股可享权益需另核。')
        return blend(asset,yield_prices(),D('.65'),'折价 PB','股息法')
    cycle=family in ('energy','metal','chemical')
    norm=median(eps) if cycle else median(eps[:3])
    if not pos(norm) or not pos(ttm):raise Gap('正常化或滚动盈利非正，无法使用盈利法。')
    norm=min(norm,ttm)
    if cycle:
        caps=('8','11','15') if family!='metal' else ('12','17','22')
    else:caps=('16','22','28') if family=='growth' else ('12','16','21')
    pe=multiples('pe',caps)
    scale=[D('.75'),D(1),D('1.25')] if cycle else [D('.85'),D(1),D('1.15')]
    market=[norm*m*s for m,s in zip(pe,scale)]
    calc.append(('五年' if cycle else '三年')+f'每股盈利中位数与滚动盈利取低值 {fmt(norm,3)} 元，乘以 '+' / '.join(map(per,scale))+' 及各档历史 PE。')
    if ttm>norm*D('1.75') or ttm<median(eps[:3])*D('.65'):
        notes.append('近期盈利偏离历史中枢，需确认经营规模或周期发生的变化。')
    if family=='energy':
        if not pos(fcf) or pos(dps) and fcf<dps:notes.append('历史现金流中位数不足以确认分红覆盖。')
        return blend(market,yield_prices(),D('.6'),'盈利法','股息法')
    if not pos(fcf) or family=='metal':
        if not pos(fcf):notes.append('缺少正的五年现金流中位数，无法交叉验证。')
        if family=='metal':notes.append('未核实可采储量、成本曲线和产量计划，缺少资源价值对照。')
        calc.append('仅使用盈利法，结果为 '+triple(market)+' 元。')
        return market
    growth={'growth':[-2,5,9],'home':[-2,3,6],'chemical':[-4,1,5]}[family]
    start=min(norm,fcf)
    flow=[dcf(start,D(g)/100,D(r)/100,D(t)/100) for g,r,t in zip(growth,(13,11,10),(0,2,3))]
    calc.extend([f'现金流折现起点取每股现金流中位数与正常化盈利较低值 {fmt(start,3)} 元。前五年增速 '+ ' / '.join(f'{g}%' for g in growth)+'，折现率 13% / 11% / 10%，永续增速 0% / 2% / 3%。',
      '逐年折现五年现金流，加上第六年现金流 ÷（折现率 − 永续增速）的折现值。简化现金流模型未做净债务调整。'])
    if family=='growth':
        calc.append('未取得可靠前瞻增长预测，PEG 不参与定价。')
    return blend(market,flow,D('.45') if family=='growth' else D('.6'),'盈利法','简化现金流折现')


def evaluate(center,code,quote=None,stamp='',today=None):
    today=today or api.today()
    v=dict(code=code,version=VERSION,inputs=[],calc=[],warnings=[],margin=None,cheap=None,
           confidence='不足',zone='暂缺估值',calculated=api.now()[:19].replace('T',' '))
    try:
        family,fs,hist,eq,div,ind_day=dataset(center,code,str(today))
        day=hist[0][0]
        price=dec(quote)
        use=pos(price) and day<=stamp[:10]<=str(today)
        if not use:price=hist[0][1]
        asof=stamp if use else day
        v.update(method=METHODS[family],price=price,source='持仓快照' if use else '理杏仁收盘',
                 asof=asof,history=day,since=hist[-1][0],period=fs[0][0],industryDay=ind_day,
                 filing=api.data_day(fs[0][1]['reportDate']),risk=RISKS[family])
        v.update(metrics(hist,price))
        if (today-date.fromisoformat(asof[:10])).days>7:raise Gap('已超过七天没有新价格。')
        if (today-date.fromisoformat(day)).days>14:raise Gap('估值序列超过两周未更新。')
        if (today-date.fromisoformat(fs[0][0])).days>200:raise Gap('最近财报期过旧，需更新后再评估。')
        if len(hist)<720:v['warnings'].append('本地估值序列不足 720 个交易日。')
        if v['filing']>day:v['warnings'].append('最新财报晚于倍数基准日，需更新历史估值后重算。')
        if eq[0][0]>day:v['warnings'].append('股本在估值数据日之后发生变化，倍数需要重算。')
        basis='pb' if family in ('bank','build','farm') else 'pe'
        v['basis']=basis.upper()
        rank=v[basis]['rank']
        if rank is not None:v['cheap']=100-rank
        v['inputs'].append(f'估值基准日 {day}，收盘 {fmt(hist[0][1])} 元。PE 与 PB 按快照价格等比例更新，假定盈利和净资产分母不变。')
        values=[rounded(x) for x in scenario(family,fs,hist,eq,div,v)]
        if not all(pos(x) for x in values) or not values[0]<values[1]<values[2]:
            raise Gap('三种情景不满足正值及递增条件，暂停定价。')
        base=values[1]
        v['values']=values
        if v['warnings']:
            v.update(zone='仅情景参考',confidence='低')
        else:
            cuts=[rounded(base*D(a)) for a in ('.75','.9','1.1','1.25')]
            ix=sum(price>=a for a in cuts)
            v.update(confidence='中等',cuts=cuts,zoneIndex=ix,
                     zone=['深度低估','低估','合理','偏高','高估'][ix],
                     margin=rounded(100*(1-price/base),2))
    except Gap as e:v['warnings'].append(str(e))
    except (Issue,OSError,TypeError,ValueError,ArithmeticError,KeyError,IndexError):
        v['warnings'].append('本地数据不可用或字段异常，请检查数据中心。')
    return v

def batch(center,codes,portfolio):
    keys=list(dict.fromkeys(codes.split(',')))
    if not 1<=len(keys)<=60 or not all(re.fullmatch('[0-9]{6}',k) for k in keys):
        raise Issue('请提供有效的 A 股代码。')
    held={p['code']:p for p in portfolio.get('positions',[]) if p['category']=='A 股个股'}
    results={}
    for code in keys:
        p=held.get(code,{})
        try:
            result=evaluate(center,code,p.get('price'),portfolio.get('stamp',''))
            result['cost']=p.get('cost')
            results[code]=result
        except Exception:
            results[code]=dict(code=code,zone='暂缺估值',warnings=['读取本地文件失败，请检查数据中心。'])
    return results
