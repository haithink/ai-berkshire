"""Derived local evidence. No network, credentials or holdings."""
import json,sys,sqlite3,statistics,math,re,zlib,unicodedata
from pathlib import Path
from datetime import date,timedelta
from contextlib import closing
from collections import defaultdict
from research import exact as D
import lxr_api as lx
from local_evidence import get
sys.path.insert(0,str(Path(__file__).with_name('data_vendor')))
import duckdb

HOME=Path('D:/InvestmentData/MarketResearch')
DATA=Path('D:/InvestmentData/Lixinger')
CACHE=HOME/'evidence.sqlite3'
PILOT='600036 000001 601318 600030 600519 000858 000333 600900 601088 600938 603993 600028 601668 000002 600309 002714 600276 300760 300750 002594 688981 688256 600031 603556 601012 000063 300059 920000 920002 920009'.split()
FORM={'bank':'银行','insurance':'保险','security':'证券','other_financial':'其他金融'}
def encode(v):return json.dumps(v,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def flagged(name):
    n=re.sub(r'\s','',unicodedata.normalize('NFKC',str(name)).upper())
    return not n or bool(re.search(r'(?:^|^S|^XD|^XR|^DR)\*?ST|退市|退$',n))
def universe(items):
    return {r['stockCode']:r for r in items if r.get('market')=='a' and r.get('exchange') in ('sz','sh','bj')
            and re.fullmatch(r'[0-9]{6}',r['stockCode']) and not r['stockCode'].startswith('689')
            and r.get('listingStatus')=='normally_listed' and not flagged(r.get('name','')) and (r.get('ipoDate') or '')[:10]<=str(lx.today())}
def directory():
    with closing(sqlite3.connect((DATA/'index.sqlite3').as_uri()+'?mode=ro',uri=True)) as db:
        return [json.loads(x[0]) for x in db.execute('select body from companies')]
def cache():
    HOME.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(CACHE,timeout=30)
    c.execute('pragma journal_mode=wal')
    c.execute('create table if not exists facts(code primary key,stamp,body)')
    return c
def number(x,n=3):
    if x is None or isinstance(x,bool):return
    try:
        f=float(x)
        if math.isfinite(f):return round(f,n)
    except (TypeError,ValueError):pass
def div(a,b,k=1):
    return number(D(a)*D(k)/D(b)) if a is not None and b is not None and b>0 else None
def field(r,path):return get(r,path)
def statement(day,r):
    f=lambda k:field(r,k)
    rev=f('ps.toi')
    if rev is None:rev=f('ps.oi')
    profit=f('ps.npatshaoehopc')
    equity=f('bs.tetoshopc')
    oc=f('cfs.ncffoa');cap=f('cfs.cpfpfiaolta')
    def yi(x):return div(x,100000000)
    def pct(k):return div(f('m.'+k),1,100)
    return dict(end=day,filed=r.get('reportDate','')[:10],revenue=yi(rev),profit=yi(profit),eps=number(f('ps.beps'),5),
        ocf=yi(oc),capex=yi(cap),fcf=yi(oc-cap) if oc!=None and cap!=None and cap>=0 else None,
        roe=pct('wroe') if pct('wroe')!=None else pct('roe'),roic=pct('roic'),gross=pct('gp_m'),
        net=div(f('ps.np'),rev,100),debt=div(f('bs.tl'),f('bs.ta'),100),cash=div(oc,f('ps.np')),
        equity=yi(equity),assets=yi(f('bs.ta')),ar=yi(f('bs.ar')),inventory=yi(f('bs.i')),goodwill=div(f('bs.gw'),equity,100),
        rd=div(f('ps.rade'),rev,100),risk={k:v for k,v in {
        '息差%':pct('nim'),'不良%':pct('npl_tlaatc_r'),'逾期%':pct('tol_tlaatc_r'),'拨备覆盖%':pct('llr_npl_r'),
        '核心一级资本%':pct('ct1car'),'新业务价值亿':yi(f('m.nbv')),'净资本亿':yi(f('m.pc_nc')),
        '风险覆盖%':pct('pc_rcr'),'杠杆倍数':number(f('m.l'))}.items() if v!=None})
def collect(con,c,form):
    day=str(lx.today())
    def rows(k,n):
        path=DATA/'Parquet'/k/(c+'.parquet')
        if not path.is_file():return []
        return con.execute('select day,body from read_parquet(?) where day<=? order by day desc,pos limit ?',[str(path),day,n]).fetchall()
    def parsed(k,n):
        for d,raw in rows(k,n):
            r=json.loads(raw)
            if r.get('currency','CNY')!='CNY' or (k!='industries' and r.get('stockCode',c)!=c):continue
            if any(str(r.get(a) or '')[:10]>day for a in ('declarationDate','reportDate','paymentDate')):continue
            yield d,r
    def first(k):
        return next(parsed(k,4),('',{}))
    ind=[(r.get('stockCode',''),r.get('name','')) for d,r in parsed('industries',40) if r.get('source')=='sw_2021']
    ind=sorted(set(ind))
    sector=next((v for k,v in ind if k.endswith('0000')),None) or FORM.get(form,'未分类')
    sub=next((v for k,v in ind if k.endswith('00') and not k.endswith('0000')),None) or sector
    data={}
    finance=form!='non_financial'
    for k in (['fs-core'] if finance else ['fs','fs-more-04','fs-more-02']):
        for d,r in parsed(k,46):
            if not r.get('reportDate') or ('12-31' not in d and d<str(int(day[:4])-2)):continue
            if d not in data or r['reportDate']>data[d]['reportDate']:
                if k in ('fs','fs-core'):data[d]=r
            elif r['reportDate']==data[d]['reportDate']:
                for cat,x in r.get('q',{}).items():
                    if cat=='m':data[d]['q'].setdefault(cat,{}).update(x)
                    if cat=='ps' and 'rade' in x:data[d]['q']['ps']['rade']=x['rade']
    fs=[statement(d,data[d]) for d in sorted(data,reverse=True)]
    eqday,eq=first('equity-change')
    shares=eq.get('capitalization')
    divs=defaultdict(float)
    for d,r in parsed('dividend',70):
        if r.get('status')=='implemented' and r.get('fsEndDate') and r.get('dividend')!=None:
            divs[r['fsEndDate'][:4]]+=r['dividend']
    hist=[]
    for d,r in parsed('value-core' if finance else 'fundamental',1300):
        if r.get('sp'):hist.append([d,r['sp'],r.get('pe_ttm'),r.get('pb'),r.get('dyr')])
    prices=[(d,json.loads(raw).get('close')) for d,raw in rows('price-fc',1300)]
    prices=[v for d,v in reversed(prices) if v and v>0 and d>=str(lx.today()-timedelta(days=1826))]
    peak=0;dd=0
    for x in prices:
        peak=max(peak,x);dd=min(dd,x/peak-1)
    vol=statistics.stdev(math.log(x/y) for x,y in zip(prices[1:],prices))*math.sqrt(250) if len(prices)>=120 else None
    notices=[dict(date=d,title=r.get('linkText','')[:115],url=r.get('linkUrl','')[:650]) for d,r in parsed('announcement',8)]
    risks=[d+' '+str(r.get('linkText',''))[:90] for kind in ('measures','inquiry') for d,r in parsed(kind,2) if d>=str(lx.today()-timedelta(days=1096))]
    pd,pr=first('pledge')
    rd,rc=first('operation-revenue-constitution')
    products=sorted([r for r in rc.get('dataList',[]) if r.get('classifyType')=='products' and r.get('itemName') not in ('合计','总计') and r.get('revenue')],key=lambda r:-r['revenue'])
    return dict(fs=fs,sector=sector,sub=sub,shares=shares,shareDay=eqday,divs={k:round(v,5) for k,v in divs.items()},hist=hist,
        business=(first('profile')[1].get('businessScope') or '')[:155],products=[r['itemName'][:42] for r in products[:4]],segDay=rd,
        notices=notices,risks=risks,pledgeDay=pd,pledge=div(pr.get('accumulatedPledgePercentageOfTotalEquity'),1,100),
        drawdown=number(dd*100,2) if len(prices)>=120 else None,volatility=number(vol*100,2) if vol else None,days=len(prices))
def stamp(code):
    return max((p.stat().st_mtime_ns for k in ('fs','fs-core','fundamental','value-core','dividend','announcement','equity-change','industries','price-fc','fs-more-04') if (p:=DATA/'Parquet'/k/(code+'.parquet')).is_file()),default=0)
def build(items,report=lambda *a:None,stop=lambda:False):
    with closing(cache()) as db,closing(duckdb.connect(':memory:',config={'threads':1,'memory_limit':'256MB'})) as con:
        old=dict(db.execute('select code,stamp from facts'))
        for ix,c in enumerate(dict.fromkeys(PILOT+sorted(items))):
            if stop():break
            if c not in items:continue
            st=stamp(c)
            if old.get(c)!=st:
                try:
                    data=collect(con,c,items[c].get('fsTableType','non_financial'))
                    db.execute('insert or replace into facts values(?,?,?)',(c,st,zlib.compress(encode(data).encode(),2)))
                except Exception as e:
                    report(ix,c,type(e).__name__)
            if ix%25==0:
                db.commit();report(ix,c,'')
        db.commit()
def cached(db,code):
    row=db.execute('select body from facts where code=?',(code,)).fetchone()
    if row:return json.loads(zlib.decompress(row[0]))
if __name__=='__main__':
    def note(i,c,error):
        if error or i%500==0:print(i,c,error,flush=True)
    build(universe(directory()),note)

METHODS={
 '银行':'息差、零售逾期迁移、信用成本、拨备与资本约束',
 '证券':'市场周期、自营波动、净资本、风险覆盖与杠杆',
 '保险':'新业务价值、内含价值、投资回报与偿付能力',
 '其他金融':'资金期限、杠杆与信用损失',
 '周期':'周期中枢利润、商品价格、单位成本、储量与扩产',
 '消费':'品牌、定价、渠道库存与真实动销',
 '制造':'资本回报、在手订单、产能利用和应收周转',
 '科技':'研发效率、技术替代与客户集中度',
 '医药':'研发管线、专利到期、集采与商业化',
 '公用':'现金流、负债成本、资本开支与分红覆盖',
 '资产':'净资产折损、应收回收与资金链'}
def family(form,sector):
    if form in FORM:return FORM[form]
    for k,v in [('周期','石油石化 煤炭 基础化工 钢铁 有色金属 农林牧渔 建筑材料'),('消费','食品饮料 社会服务 商贸零售 美容护理 家用电器 纺织服饰'),('科技','电子 计算机 通信 传媒'),('医药','医药生物'),('公用','交通运输 公用事业 环保'),('资产','房地产 建筑装饰')]:
        if sector in v.split():return k
    return '制造'
def delta(x,y):
    z=div(x,y,100)
    return number(z-100) if z!=None else None
def annual_growth(series):
    if len(series)<3 or not all(x!=None and x>0 for x in [series[0],series[-1]]):return
    return number(100*((D(series[0])/D(series[-1]))**(D(1)/(len(series)-1))-1))
def assess(r,meta,quote,now):
    c=meta['stockCode'];fs=r['fs'];hist=r['hist']
    group=family(meta.get('fsTableType'),r['sector'])
    fin=group in FORM.values()
    top=fs[0] if fs else {}
    annual=[x for x in fs if x['end'].endswith('12-31')][:10]
    prior=next((x for x in fs if x['end']==str(int(top['end'][:4])-1)+top['end'][4:]),{})
    def vals(k,n=10):return [a[k] for a in annual[:n]]
    def continuous(n):
        return n>0 and len(annual)>=n and int(annual[0]['end'][:4])-int(annual[n-1]['end'][:4])==n-1
    def med(k,n):
        a=vals(k,n)
        return statistics.median(a) if continuous(n) and None not in a else None
    def change(k):return delta(top.get(k),prior.get(k))
    def run(k):
        for ix,a in enumerate(annual):
            if not continuous(ix+1) or not (a.get(k) or 0)>0:return ix
        return len(annual)
    for a in annual:a['dps']=r['divs'].get(a['end'][:4])
    dps=annual[0]['dps'] if annual else None
    px=quote.get('price') or (hist[0][1] if hist else None)
    day=quote.get('day') or (hist[0][0] if hist else '')
    hist=[x for x in hist if day and x[0]>=str(date.fromisoformat(day)-timedelta(days=1826)) and x[0]<=day]
    shares=r.get('shares')
    risk=[];missing=[]
    def per(amount):return div(amount,shares,10**8)
    def ttm(k):
        if not annual or not top:return
        if top==annual[0]:return top[k]
        if int(annual[0]['end'][:4])!=int(top['end'][:4])-1:return
        x,y,z=top.get(k),prior.get(k),annual[0].get(k)
        if None not in (x,y,z):return number(D(x)-D(y)+D(z))
    eps=per(ttm('profit'));bps=per(top.get('equity'))
    pe=div(px,eps);pb=div(px,bps)
    yieldrate=div(dps,px,100)
    def rank(v,col):
        a=[x[col] for x in hist if x[col]!=None and x[col]>0]
        return div(sum(x<=v for x in a),len(a),100) if v and v>0 and len(a)>=240 else None
    multiple='PB' if fin or group=='资产' else 'PE'
    if not quote:missing.append('腾讯快照缺失，使用历史价格')
    if not day or (now-date.fromisoformat(day)).days>7:missing.append('价格过期')
    if not top or (now-date.fromisoformat(top['end'])).days>200:missing.append('财报缺失或过期')
    if not continuous(5):missing.append('连续五年年报不足')
    if len(hist)<720:missing.append('历史估值不足720日')
    if not shares:missing.append('股本缺失')
    if not r['products'] and not r['business']:missing.append('主营结构待补')
    if top and top.get('profit')!=None and top['profit']<=0:risk.append('本期亏损')
    if (change('profit') or 0)<-30:risk.append('归母利润同比下降超过30%')
    if not fin:
        if (top.get('goodwill') or 0)>30:risk.append('商誉超过归母净资产30%')
        if (top.get('debt') or 0)>75:risk.append('资产负债率超过75%')
        if change('revenue')!=None:
            for key,label in [('ar','应收'),('inventory','存货')]:
                if change(key)!=None and change(key)>change('revenue')+25:risk.append(label+'增速超过收入25个百分点')
        if (med('fcf',5) or 0)<=0:risk.append('五年自由现金流中位数非正或缺失')
    if len(r['risks']):risk.append('近三年有问询或监管记录，需核对性质')
    if (r['pledge'] or 0)>=20:risk.append('历史质押披露比例较高，需核对解除情况')
    if (top.get('risk') or {}).get('逾期%',0)>prior.get('risk',{}).get('逾期%',999):risk.append('逾期贷款占比同比上升')
    if group=='银行':missing.append('零售迁徙率与信用成本仍需单独核验')
    prices=[];reason='';assumptions=[]
    roes=vals('roe',5)
    midroe=med('roe',5)
    if multiple=='PB':
        reason='归母净资产 × 情景 PB'
        if bps and bps>0 and midroe!=None and midroe>0 and eps and eps>0:
            sustainable=min(D(midroe)/100,D(eps)/D(bps),D('.14'))
            for shift,ret,g,cap in [(-3,14,0,'.75'),(-1,12,2,'1.25'),(1,11,3,'1.65')]:
                multiple_i=max(D('.1'),min(D(cap),(sustainable*100+shift-g)/(ret-g)))
                if group=='资产':multiple_i*=D('.75')
                assumptions.append(f'ROE {sustainable*100+shift:.2f}%，要求回报 {ret}%，增长 {g}%，PB 上限 {cap}，实际 {multiple_i:.3f} 倍')
                prices.append(number(D(bps)*multiple_i,2))
            reason+=f'。每股净资产 {bps} 元，PB 取 (ROE−增长)/(回报−增长)，下限0.1倍'+('，资产折价25%' if group=='资产' else '')
    else:
        norm=per(med('profit',5 if group=='周期' else 3))
        caps={'周期':[8,11,15],'科技':[14,20,27],'医药':[14,20,26],'消费':[12,18,24],'公用':[10,14,18]}.get(group,[10,15,20])
        histpe=sorted(D(x[2]) for x in hist if x[2] and x[2]>0)
        reason='正常化盈利 × 历史正 PE 分位（设行业上限）'
        if norm and norm>0 and eps and eps>0 and len(histpe)>=240:
            norm=D(min(norm,eps));fcf=per(med('fcf',5))
            reason+=f'。滚动及近{"五" if group=="周期" else "三"}年归母盈利中位数取低，每股 {norm} 元'
            for j,(scale,limit) in enumerate(zip([75,100,120],caps)):
                mult=min(histpe[(len(histpe)-1)*(j+1)//4],D(limit))
                value=norm*scale/100*mult
                if group=='公用' and fcf and fcf>0:
                    value=value*D('.6')+D(fcf)*D('.4')/D(['.1','.08','.06'][j])
                prices.append(number(value,2))
                assumptions.append(f'盈利系数 {scale}%，PE 第{25*(j+1)}分位，上限{limit}，取 {mult:.2f} 倍')
            if group=='公用' and fcf and fcf>0:reason+=f'。盈利法60%，五年每股自由现金流中位数 {fcf} 元按10%/8%/6%资本化占40%'
    if not (px and px>0 and len(prices)==3 and 0<prices[0]<prices[1]<prices[2]) or any('过期' in x for x in missing):
        prices=[];missing.append('情景定价依据不足')
    margins=[number(100*(1-D(px)/D(v)),2) for v in prices]
    f=annual[0] if annual else {}
    if quote.get('pb') and pb and abs(pb/quote['pb']-1)>.12:missing.append('PB 与行情源偏差超过12%')
    if quote.get('pe') and pe and abs(pe/quote['pe']-1)>.15:missing.append('PE 与行情源偏差超过15%')
    if not continuous(len(annual)) or len(annual)<3:revC=npC=None
    else:revC,npC=annual_growth(vals('revenue')),annual_growth(vals('profit'))
    return dict(code=c,name=meta['name'],exchange=meta['exchange'],ipo=meta.get('ipoDate','')[:10],sector=r['sector'],sub=r['sub'],family=group,
       focus=METHODS[group],day=day,price=px,source='腾讯行情' if quote else '理杏仁历史',shares=shares,shareDay=r['shareDay'],
       pe=pe,pb=pb,peRank=rank(pe,2),pbRank=rank(pb,3),yieldRank=rank(div(yieldrate,100),4),
       basis=multiple,rank=rank(pb,3) if multiple=='PB' else rank(pe,2),history=hist[0][0] if hist else '',divYield=yieldrate,
       profitYears=run('profit'),divYears=run('dps'),roe5=midroe,roeStd=number(statistics.pstdev(roes)) if continuous(5) and None not in roes else None,
       profitCagr=npC,revCagr=revC,earnChange=change('profit'),revChange=change('revenue'),epsTTM=eps,bps=bps,
       cash5=med('cash',5) if not fin else None,fcf5=med('fcf',5) if not fin else None,roic5=med('roic',5),latest=top,annual=annual,
       drawdown=r['drawdown'],volatility=r['volatility'],days=r['days'],pledgeDay=r['pledgeDay'],pledge=r['pledge'],
       growthYears=max(0,len(annual)-1),risk=risk,missing=missing,values=prices,calc=reason,inputs=assumptions,margins=margins,
       margin=margins[1] if margins else None,confidence='不足' if not prices else '低' if risk or missing else '中等',
       zone=('情景低估' if margins[1]>=20 else '情景偏高' if margins[1]<-10 else '情景合理') if prices else '待估值',
       business=r['business'],products=r['products'],segDay=r['segDay'],regulatory=r['risks'],notices=r['notices'])
