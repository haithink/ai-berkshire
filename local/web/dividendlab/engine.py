from data import *
from functools import lru_cache
def rebalance(e,c,w,k):
    assert e>=0 and c>=0 and 0<=w<=1 and 0<=k<=.1
    diff=w*(e+c)-e
    a=diff/(1+w*k if diff>=0 else 1-w*k)
    fee=abs(a)*k
    x,y=e+a,c-a-fee
    assert min(x,y)>-1e-7 and abs(x-w*(e+c-fee))<1e-7
    return max(x,0.),max(y,0.),abs(a),fee
def xirr(flows):
    # Future value at final date. Positive terminal flow, all contributions earlier.
    end,final=flows[-1]
    assert final>0 and all(d<end and x<0 for d,x in flows[:-1])
    yr=np.array([(end-d).days/365 for d,x in flows[:-1]])
    amt=np.array([-x for d,x in flows[:-1]])
    def fv(r):return (amt*(1+r)**yr).sum()
    lo,hi=-1.,1.
    while fv(hi)<final:hi=hi*2+1
    for n in range(70):
        m=(hi+lo)/2
        if fv(m)<final:lo=m
        else:hi=m
    assert abs(fv(m)-final)<final*1e-9
    return m
def ranks(q,dt,y):
    start=dt-pd.DateOffset(years=y)
    if start<q.index[0]:return None
    t=q.loc[start:dt]
    t=t[t.index>start]
    assert len(t)>210*y and 0<=(dt-t.index[-1]).days<=10
    val=t.iloc[-1]; a=(t<=val).mean()
    return dict(end=str(dt.date()),seen=str(t.index[-1].date()),lookback=y,obs=len(t),pe=val.pe,pb=val.pb,dy=val.dy,peRank=a.pe,pbRank=a.pb,dyRank=a.dy,
        score=(a.pe+a.pb+1-a.dy)/3,dyOnly=1-a.dy,pbOnly=a.pb,peOnly=a.pe)
def target(p,low=.20,floor=.5):
    return 1. if p<=low else floor if p>=1-low else (1+floor)/2
def signals(rawval):
    eom=days[days.to_period('M')!=days.to_series().shift(-1).dt.to_period('M').to_numpy()]
    assert str(eom[-1].date())==cut
    result={};out=[]
    for i in names:
        for y in (3,5,7,10):
            a=[]
            for dt in eom[eom>='2012-12-01']:
                r=ranks(rawval[i],dt,y)
                if r is None:continue
                ix=days.get_loc(dt)
                r.update(index=i,exec=str(days[ix+1].date()) if ix+1<len(days) else '',weight=target(r['score']))
                if r['exec']:a.append(r)
                out.append(r)
            if a:result[i,y]=pd.DataFrame(a).set_index('exec')
    csv(out,'signals')
    return result,[r for r in out if not r['exec'] or r['end']=='2026-11-30']
labels={'hold':'一次买入','stage':'等分12个月买入','static':'固定75%','matched':'等平均仓位¹','tactical':'估值调仓','dca':'普通定投','variable':'估值定投','dyOnly':'仅股息率','peOnly':'仅PE','pbOnly':'仅PB','mild':'温和调仓'}
def simulate(price,sig,kind='hold',*,cash=.015,cost=.0005,drag=0,low=.2,matched=None,slot=None,key='score',save=None):
    s=price.loc[sig.index[0]:];dates=s.index
    assert dates[0]==pd.Timestamp(sig.index[0]) and dates[-1]==pd.Timestamp(cut)
    loc=dates.get_indexer(pd.to_datetime(sig.index))
    assert min(loc)==0 and np.all(np.diff(loc)>0) and len(loc)==len(dates.to_period('M').unique())
    assert all(pd.to_datetime(sig.end)<dates[loc])
    schedule=dict(zip(loc,sig[key].values))
    rf=(1+cash)**(np.diff(dates.values).astype('timedelta64[D]').astype(float)/365)
    gr=(s.values[1:]/s.values[:-1])*(1-drag)**(np.diff(dates.values).astype('timedelta64[D]').astype(float)/365)
    dca=kind in ('dca','variable')
    e=c=0.;flows=[];paid=0.;turn=0.;count=0;months=0
    hist=[];events=[]
    for ix in range(len(dates)):
        if ix:
            e*=gr[ix-1]
            c*=rf[ix-1]
        if ix in schedule:
            p=schedule[ix];dt=dates[ix]
            deposit=1000 if dca else 100000 if not ix else 0
            if deposit:flows.append((dt,-deposit));c+=deposit
            prev=e+c
            old=e
            if kind in ('stage','dca','variable'):
                budget=(100000/12 if months<11 else c) if kind=='stage' else 1000 if kind=='dca' else (1500 if p<=low else 500 if p>=1-low else 1000)
                spend=min(budget,c)
                a=spend/(1+cost);fee=cost*a;e+=a;c-=spend
            else:
                w=1 if kind=='hold' else .75 if kind=='static' else matched if kind=='matched' else target(p,low,.75 if kind=='mild' else .50)
                e,c,a,fee=rebalance(e,c,w,cost)
            assert min(c,e)>=0 and abs(e+c+fee-prev)<1e-6
            if a>1e-6:count+=1
            paid+=fee;turn+=a/prev;months+=1
            if save is not None:events.append(dict(case=slot,kind=kind,signal=sig.end.iloc[months-1],date=dt.date(),score=p,deposit=deposit,netBuy=e-old,expense=fee,risk=e,cash=c,total=e+c))
        hist.append((e+c,e/(e+c)))
    h=np.array(hist);nav=h[:,0];terminal=nav[-1]
    years=(dates[-1]-dates[0]).days/365
    stats=dict(case=slot,kind=kind,start=str(dates[0].date()),end=cut,months=months,capital=-sum(x for dt,x in flows),terminal=terminal,avg=h[:-1,1].mean(),cash=c,fee=paid,orders=count,turnover=turn/years,annual=xirr(flows+[(dates[-1],terminal)]))
    if not dca:
        g=np.r_[1.,nav/1e5]
        r=g[1:]/g[:-1]-1
        dd=1-g/np.maximum.accumulate(g)
        stats.update(mdd=dd.max(),vol=r.std(ddof=1)*np.sqrt(252),sharpe=(r.mean()-((1+cash)**(years/len(r))-1))/r.std(ddof=1)*np.sqrt(252))
        assert abs((terminal/1e5)**(1/years)-1-stats['annual'])<1e-8
    if save is not None:save.extend(events)
    return stats,pd.Series(nav,index=dates)
def test():
    for e in [0,1,12345]:
        for c in [0,1,54321]:
            for w in [0,.2,.75,1]:
                for k in [0,.0005,.1]:
                    a,b,v,f=rebalance(e,c,w,k)
                    assert abs(a+b+f-e-c)<1e-7 and abs(a-e)-v<1e-8 and min(a,b)>=0 and abs(a-w*(a+b))<1e-7
    t=pd.Timestamp('2021-01-01');yr=pd.Timedelta(days=365)
    assert abs(xirr([(t,-100),(t+yr,-100),(t+2*yr,231)])-.1)<1e-10
    assert abs(xirr([(t,-100),(t+yr,90)])+.1)<1e-10
    assert target(.2)==1 and target(.8)==.5 and target(.5)==.75
