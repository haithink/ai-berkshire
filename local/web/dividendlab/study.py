from engine import *
def main():
    test()
    q,l,funds,details,overlap=base()
    signalsByIndex,latest=signals(q)
    stats=[];monthly=[];bands=[];rolling=[];curves={};ranges=[];robust=[];returns={};allnav=[]
    cases=[
      ('cn','000922',5,'2013-06-01'),('sh','000015',5,'2013-06-01'),
      ('lv','H30269',5,'2019-01-01'),('l100','930955',5,'2022-06-01'),
      ('fund1','515180',5,'2020-01-01'),('fund2','510880',5,'2020-01-01'),
      ('hk1','159569',3,'2025-04-01'),('hk2','513830',3,'2025-04-01'),
      ('cnNew','000922',5,'2020-01-01'),('shNew','000015',5,'2020-01-01')]
    for slot,c,y,start in cases:
        i=mapping.get(c,c);px=l[c];s=signalsByIndex[i,y].loc[start:].copy()
        assert s.index[0][:7]==start[:7]
        case={'case':slot,'asset':c,'target':i,'y':y,'name':(short[c]+' '+c) if c in mapping else names[i],'first':s.index[0],'end':cut}
        ranges.append(case)
        def sim(kind,signal=s,**kw):
            return simulate(px,signal,kind,slot=slot,**kw)
        paths={};mean=None
        for k in ['hold','stage','static','tactical','matched','mild','dyOnly','pbOnly','peOnly','dca','variable']:
            st,paths[k]=sim(k,matched=mean,key=k if k.endswith('Only') else 'score',save=monthly)
            if k=='tactical':mean=st['avg']
            stats.append(st)
            if k=='hold':assert abs(st['terminal']-1e5*px.iloc[-1]/px.loc[s.index[0]]/1.0005)<1e-6
            if k=='dca':assert abs(st['terminal']-(1000/1.0005/px.loc[pd.to_datetime(s.index)]).sum()*px.iloc[-1])<1e-6
        v=pd.DataFrame(paths)
        z=v.copy();z['case']=slot;z['day']=z.index
        allnav.append(z)
        m=v.groupby(v.index.to_period('M')).tail(1)
        curves[slot]={'dates':m.index.strftime('%Y-%m-%d').tolist(),**{k:m[k].round(2).tolist() for k in paths}}
        for n in [36,60]:
            ix=m.index[m.index.to_period('M')<pd.Period(cut,'M')]
            u=v.loc[ix,['hold','static','tactical','matched','mild']].pct_change(n).dropna()
            for k in ['tactical','mild']:
                for b in ['hold','static','matched'] if k=='tactical' else ['hold']:
                    if len(u):
                        rolling.append(dict(case=slot,months=n,kind=k,ref=b,n=len(u),wins=int((u[k]>u[b]).sum()),rate=(u[k]>u[b]).mean(),median=(u[k]-u[b]).median()))
        # From first trading day's close after signal to the same point 12 trading months later.
        forward=px.loc[pd.to_datetime(s.index)].pct_change(12).shift(-12)
        for lab,mask in [('便宜',s.score<=.2),('中间',(s.score>.2)&(s.score<.8)),('偏贵',s.score>=.8)]:
            h=forward[mask.values].dropna()
            if len(h):bands.append(dict(case=slot,label=lab,n=len(h),avg=h.mean(),median=h.median(),up=(h>0).mean(),worst=h.min(),best=h.max()))
        tests=[('主规则',{}),('现金0%',dict(cash=0)),('现金3%',dict(cash=.03)),('单边10bp',dict(cost=.001)),('单边20bp',dict(cost=.002)),('10/90分位',dict(low=.1)),('30/70分位',dict(low=.3))]
        if c in ['000922','000015']:tests+=[('按现行基金费率模拟',dict(drag=.002 if c=='000922' else .006))]
        for desc,kw in tests:
            aa={k:sim(k,**kw)[0] for k in ('hold','static','tactical','dca','variable')}
            robust.append(dict(case=slot,scenario=desc,start=s.index[0],hold=aa['hold']['annual'],static=aa['static']['annual'],timing=aa['tactical']['annual'],timingDD=aa['tactical']['mdd'],dca=aa['dca']['annual'],variable=aa['variable']['annual']))
        if slot in ('cn','sh'):
            for yr in [3,5,7]:
                ss=signalsByIndex[i,yr].loc['2015-06-01':]
                aa={k:sim(k,ss)[0] for k in ('hold','static','tactical','dca','variable')}
                robust.append(dict(case=slot,scenario=str(yr)+'年窗口同起点',start=ss.index[0],hold=aa['hold']['annual'],static=aa['static']['annual'],timing=aa['tactical']['annual'],timingDD=aa['tactical']['mdd'],dca=aa['dca']['annual'],variable=aa['variable']['annual']))
    # Common dates within each pair of ETF NAV series; no hindsight portfolio allocation.
    for a,b in [('510880','515180'),('159569','513830')]:
        z=pd.concat([funds[x].nav_tr.rename(x) for x in (a,b)],axis=1).dropna()
        for x in [a,b]:
            r=z[x];returns[x]=dict(start=str(z.index[0].date()),end=cut,total=r.iloc[-1]/r.iloc[0]-1,annual=(r.iloc[-1]/r.iloc[0])**(365/(z.index[-1]-z.index[0]).days)-1,mdd=1-(r/r.cummax()).min())
    for name,t in [('results',stats),('cases',ranges),('rolling',rolling),('forward',bands),('sensitivity',robust),('ledger',monthly),('nav',pd.concat(allnav)),('nav-comparison',[{'code':k,**v} for k,v in returns.items()])]:csv(t,name)
    obj=dict(cases=ranges,metrics=stats,curves=curves,forward=bands,rolling=rolling,sensitivity=robust,latest=latest,funds=details,overlap=overlap,comparison=returns)
    (OUT/'study.json').write_text(json.dumps(obj,ensure_ascii=False,allow_nan=False,default=lambda x:x.item()),'utf8')
    print(pd.DataFrame(stats).pivot(index='case',columns='kind',values='annual').round(4).to_string())
    print(pd.DataFrame(returns))
if __name__=='__main__':main()
