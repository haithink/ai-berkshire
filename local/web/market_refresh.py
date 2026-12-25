"""Free public refreshes. All Lixinger requests use the running data center's gate."""
import json,re,time,threading
from datetime import datetime,timedelta
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import research as R
import market_facts as F
import lxr_api as api
import lxr_expand as expansion

def request(center,kind,params,stop):
    if not hasattr(center.clients,'client'):center.clients.client=center.client()
    while not stop():
        with center.gate,center.lock,center.db() as db:
            delay=center.pace.reserve(db,'market:'+kind)
            if not delay:
                center.pace.busy+=1
                center.pace.last_start=time.monotonic()
                generation=center.pace.generation
                break
        time.sleep(min(delay,.4))
    else:raise InterruptedError()
    try:
        reply=center.clients.client(kind,params)
        with center.db() as db:center.pace.success(db,generation)
        return reply
    except api.Transient as e:
        with center.db() as db:center.pace.slow(db,generation,getattr(e,'cooldown',None),'研究数据暂不可用',e.retry_after)
        raise
    finally:
        with center.lock:center.pace.busy-=1

def directory(center,stop):
    rows=[];total=None
    for i in range(40):
        reply=request(center,'company',dict(pageIndex=i,includeDelisted=False),stop)
        if not total:total=reply.get('total')
        if not total or total!=reply.get('total') or not reply['data']:raise R.Issue('当日公司名单不完整')
        rows.extend(reply['data'])
        if len(rows)>=total:break
    if len(rows)!=total or len({r['stockCode'] for r in rows})!=total:raise R.Issue('公司名录分页不一致')
    items=F.universe(rows)
    if len(items)<4800 or len({r['exchange'] for r in items.values()})!=3:raise R.Issue('上市名单覆盖异常')
    return items,dict(total=total,st=sum(r.get('market')=='a' and (F.flagged(r['name']) or r.get('listingStatus') in ['special_treatment','delisting_risk_warning']) for r in rows))

def quotes(items,stop,progress):
    stocks=list(items)
    batches=[stocks[i:i+55] for i in range(0,len(stocks),55)]
    def batch(codes):
        if stop():return {}
        result={}
        symbols=[items[c]['exchange']+c for c in codes]
        try:
            txt=R.read('https://qt.gtimg.cn/q='+','.join(symbols)).decode('gb18030')
            for symbol,line in re.findall(r'v_([a-z]{2}[0-9]{6})="([^"]+)"',txt):
                r=line.split('~')
                if len(r)<47 or symbol not in symbols or symbol[2:]!=r[2]:continue
                try:d=datetime.strptime(r[30],'%Y%m%d%H%M%S')
                except ValueError:continue
                price=F.number(r[3],4)
                if not price or price<=0 or d.date()>api.today():continue
                result[r[2]]=dict(name=r[1],price=price,day=str(d.date()),stamp=d.isoformat(),pe=F.number(r[39]),pb=F.number(r[46]))
        except (ValueError,OSError,TimeoutError):pass
        time.sleep(.22)
        return result
    out={}
    with ThreadPoolExecutor(2) as pool:
        for i,part in enumerate(pool.map(batch,batches)):
            out.update(part)
            if i%10==0:progress('腾讯行情已核对 '+str(len(out))+' 家')
    if len(out)<len(items)*.85:raise R.Issue('行情覆盖不足，稍后自动重试')
    return out

def fresh_data(center,items,stop,progress):
    by=defaultdict(list)
    for c,r in items.items():by[r.get('fsTableType','non_financial')].append(c)
    today=api.today()
    result=defaultdict(dict)
    issues=[]
    for form,codes in by.items():
        for kind in ['fundamental','fs']:
            if stop():raise InterruptedError()
            metrics=api.METRICS['fs'] if form=='non_financial' else expansion.PLAN['fs-core'].get(form,[])
            if kind=='fundamental':metrics=['pe_ttm','pb','sp','dyr']
            if not metrics:continue
            if kind=='fs':
                essential=set(api.METRICS['fs'])|{'q.m.'+k+'.t' for k in ['wroe','nim','npl_tlaatc_r','llr_npl_r','tol_tlaatc_r','ct1car','nbv','pc_nc','pc_rcr','l']}
                metrics=[k for k in metrics if k in essential]
            for i in range(0,len(codes),100):
                group=codes[i:i+100]
                if i%1000==0:progress(('增量估值' if kind=='fundamental' else '复核财报')+f' · {form} {i+1}/{len(codes)}')
                try:
                    data=request(center,kind+'/'+form,dict(stockCodes=group,metricsList=metrics,
                      date='latest'),stop)['data']
                except (R.Issue,OSError) as e:
                    issues.append(kind+' '+form+' '+str(e)[:95]);break
                for row in data:
                    c=row.get('stockCode')
                    if c not in group or row.get('currency','CNY')!='CNY':continue
                    d=api.data_day(row.get('date'))
                    if d>str(today) or str(row.get('reportDate') or '')[:10]>str(today):continue
                    if kind=='fundamental' and row.get('sp'):
                        result[c].setdefault('hist',[]).append([d,row['sp'],row.get('pe_ttm'),row.get('pb'),row.get('dyr')])
                    if kind=='fs' and row.get('reportDate'):
                        result[c].setdefault('fs',[]).append(F.statement(d,row))
    return result,issues

def merge(d,fresh):
    hs={h[0]:h for h in d['hist']}
    hs.update({h[0]:h for h in fresh.get('hist',[])})
    d['hist']=[hs[k] for k in sorted(hs,reverse=True)]
    fs={r['end']:r for r in d['fs']}
    for row in fresh.get('fs',[]):
        old=fs.get(row['end'])
        if not old or old['filed']<row['filed']:fs[row['end']]=row
        elif old['filed']==row['filed']:
            for k,v in row.items():
                if v!=None and v!={}:old[k]=v
    d['fs']=[fs[k] for k in sorted(fs,reverse=True)]
    return d
