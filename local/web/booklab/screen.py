from panels import *

def actions(d,source='combined'):
    # Remove duplicate plans, retain only agreed terms.
    return d.execute(f"""select code,ex,max(pay) pay,max(period_end) as yr,max(dv) dv,
        max(amt) amt,max(coalesce(bonus,0)+coalesce(cap,0)) bonus,
        count(distinct (round(dv,6),round(coalesce(bonus,0)+coalesce(cap,0),6)))>1 bad
        from {tab(source)} where ex is not null and dt<=ex group by 1,2""").df()

def quarters(b):
    s=pd.Series(b.index,index=pd.to_datetime(b.index))
    return list(s.groupby(s.index.to_period('Q')).last().iloc[:-1].loc['2012Q4':])

def sectors(d):
    # Last published annual snapshot, use original taxonomy before 2021.
    df=d.execute(f"""select code,year(dt) as yr,sector from {tab('ind')}
      where src=if(year(dt)>=2021,'sw_2021','sw')
      qualify row_number() over(partition by code,dt order by sector)=1""").df()
    return df.pivot(index='code',columns='yr',values='sector').ffill(axis=1)

def generate_value(source='combined'):
    d=connect()
    b=benchmarks(d)
    u=Universe(d)
    qs=quarters(b)
    log('quarters',len(qs))
    # use exact quarter end quotes; actual observation rate is disclosed
    days=','.join("'"+k+"'" for k in qs)
    v=d.execute(f"""select code,dt,mc,pb,pe from {tab('val')} where dt in ({days})""").df()
    fs=d.execute(f"select * from {tab('fs')} where pub is not null order by dt,pub").df()
    a=actions(d,source)
    gates=json.loads((CACHE/'repair.json').read_text())['quarters']
    a['yr']=a.yr.dt.year
    a['paid']=a.pay.fillna(a.ex).clip(lower=a.ex)
    ind=sectors(d)
    result={}
    for day in qs:
        td=pd.Timestamp(day)
        y=td.year-(1 if td.month>=5 else 2)
        market=v[v.dt==td].set_index('code')
        market=market.loc[[c for c in market.index if u.listed(c,day)]]
        size=sum(u.listed(c,day) for c in u.info)
        gate=gates[day]
        cov,pb=gate['coverage'],gate['pb']
        x=market.loc[(market.pb>0)&(market.pb<=1.5)].copy()
        x=x.loc[[c for c in x.index if not u.st(c,day)]]
        f=fs[(fs.pub<=td)&(fs.dt<=td)]
        x['eq']=f.drop_duplicates('code',keep='last').set_index('code')['eq']
        x['sector']=ind[min(td.year-1,max(ind.columns))]
        x['big4']=False # unknown; only explicit size exemption qualifies
        x['peak']=d.execute(f"""select code,max(pb) as peak from {tab('val')}
           where dt>'{day}'::date-interval 10 year and dt<='{day}' group by code""").df().set_index('code').peak
        ann=f[(f.dt.dt.month==12)&(f.dt.dt.day==31)].pivot_table(index='code',columns=f.dt.dt.year,values='profit',aggfunc='last').reindex(columns=range(y-10,y+1))
        x['profit']=ann[y]
        x['profit10']=ann.iloc[:,:10].sum(axis=1,min_count=10)
        past=a[a.paid<=td]
        paid=past[~past.bad]
        x['yield365']=paid[paid.paid>td-pd.DateOffset(days=365)].groupby('code').amt.sum()/x.mc
        x['cash']=paid[paid.yr==y].groupby('code').amt.sum().reindex(x.index,fill_value=0)
        x['cash10']=paid[paid.yr.between(y-10,y-1)].groupby('code').amt.sum().reindex(x.index,fill_value=0)
        bad=past[past.bad|((past.dv>0)&past.amt.isna())]
        x.loc[x.index.isin(bad[bad.yr>=y-10].code),'cash10']=np.nan
        narrow,pick=rank_value(x)
        broad,relax=rank_value(x,False)
        def info(z):
            return {c:[r.sector,round(r.pb,3),round(r.pe,2),round(r.yield365,5),int(r.score)] for c,r in z.iterrows()}
        result[day]=dict(universe=size,obs=len(market),unknown_mc=0,coverage=cov,pb=pb,st=sum(u.st(c,day) for c in market.index),
            low=len(x),missing=int(x.profit10.isna().sum()),strict=len(narrow),wide=len(broad),
            audit=len(broad)-len(narrow),nohistory=sum(c not in u.hist for c in market.index),
            pick=pick,relax=relax,details=info(broad),top=list(broad.index[:100]))
        log(day,size,len(market),pb,len(narrow),len(broad))
    (CACHE/('value-'+source+'.json')).write_text(json.dumps(result,ensure_ascii=False,allow_nan=False),encoding='utf8')
if __name__=='__main__':
    generate_value('div')
    generate_value()
