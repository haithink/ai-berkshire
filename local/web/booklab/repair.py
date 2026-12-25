"""Point-in-time market gate. Keep all reconstruction out of the trading universe."""
from common import *
from pbcheck import summarize
from panels import Universe,benchmarks
from collections import Counter
S=OUT/'supplement'
def build_div(d):
    jobs=[]
    for c,(i,t,n) in meta().items():
        if not t or i>=t or t<'2005':continue
        for year in (2001,2011,2021):
            lo=max(i,f'{year}-01-01');hi=min(t,f'{year+9}-12-31')
            if lo<=hi:jobs.append(S/f'dividend-{c}-{lo}-{hi}.json')
    assert all(f.exists() for f in jobs)
    rows=[]
    codes=set()
    for f in jobs:
        c=f.name.split('-')[1]
        codes.add(c)
        for v in json.loads(f.read_text(encoding='utf8')):
            if v.get('status')!='implemented':continue
            dt=lambda k:(v.get(k) or '')[:10] or None
            rows.append([c,dt('date'),v.get('dividend'),v.get('dividendAmount'),v.get('bonusSharesFromProfit'),v.get('bonusSharesFromCapitalReserve'),dt('exDate'),dt('fsEndDate'),dt('paymentDate')])
    df=pd.DataFrame(rows,columns='code dt dv amt bonus cap ex period_end pay'.split())
    for k in ('dt','ex','period_end','pay'):df[k]=pd.to_datetime(df[k])
    assert len(df) and df.ex.notna().all()
    d.execute(f"""copy (select * from {tab('div')} union all
       select code,dt::date,dv,amt,bonus,cap,ex::date,period_end::date,pay::date from df)
       to '{CACHE.as_posix()}/combined.part' (format parquet)""")
    (CACHE/'combined.part').replace(CACHE/'combined.parquet')
    return dict(requests=len(jobs),issuers=len(codes),implemented=len(df),withRecords=df.code.nunique(),paid=int((df.dv>0).sum()),cashIssuers=df.loc[df.dv>0,'code'].nunique(),
        noRecords=sorted(codes-set(df.code)),invalid=int((df.dt>df.ex).sum()))
def build_pb(d):
    from screen import quarters
    dates=quarters(benchmarks(d))
    u=Universe(d)
    days=','.join("'"+t+"'" for t in dates)
    # Last known MC and PB per issuer at or before each signal. Include the predecessor 000022 only up to its last quote.
    old=pd.DataFrame(json.loads(next(S.glob('fundamental-000022*')).read_text()))
    old['dt']=pd.to_datetime(old.date.str[:10])
    old=old[['dt','mc','pb']].dropna()
    d.execute(f"""create temp table history as select code,dt,mc,pb from {tab('val')} where mc>0 and pb!=0
         union all select '001872',dt::date,mc,pb from old where dt<'2018-12-26'""")
    source=d.execute(f"""select code,dt,mc,pb from history where dt in ({days})""").df()
    parent=d.execute(f"""select regexp_extract(filename,'([0-9]{{6}})[.]parquet$',1) code,day::date dt,
       try_cast(left(body->>'reportDate',10) as date) pub,try_cast(body->>'$.q.bs.tetoshopc.t' as double) book
       from read_parquet(['{P.as_posix()}/fs/*.parquet','{P.as_posix()}/fs-core/*.parquet'],filename=true)
       order by dt,pub""").df()
    idx=dict(d.execute(f"""select day,cast(body->>'pb.mcw' as double) from '{P.as_posix()}/index/fundamental/000985.parquet' where day in ({days})""").fetchall())
    missing=[]
    for t in dates:
        used=set(source[source.dt==pd.Timestamp(t)].code)
        missing.extend((c,t) for c in u.info if c not in used and u.listed(c,t))
    mask=pd.DataFrame(missing,columns=['code','day'])
    # Only query the histories of missing issuers.
    last=d.execute("""select m.code,m.day,max(h.dt),arg_max(h.mc,h.dt),arg_max(h.pb,h.dt)
         from mask m left join history h on m.code=h.code and h.dt<=m.day::date group by 1,2""").fetchall()
    prior={(c,t):(dt,mc,pb) for c,t,dt,mc,pb in last}
    out={};detail=[]
    for t in dates:
        td=pd.Timestamp(t)
        pool=sorted(c for c in u.info if u.listed(c,t))
        obs={c:(mc,pb) for c,_,mc,pb in source[source.dt==td].itertuples(index=False)}
        f=parent[(parent.pub<=td)&(parent.dt<=td)].drop_duplicates('code',keep='last').set_index('code')
        a=[];b=[];count=Counter()
        for c in pool:
            if c in obs:
                mc,pb=obs[c];alt=pb
                if c=='001872' and t<'2018-12-26':count['alias']+=1
            else:
                dt,mc,pb=prior[c,t];alt=pb
                if dt is not None:
                    assert str(dt)<=t
                    count['lag']+=1
                    reason='此前市值及PB'
                    if c in f.index and f.at[c,'pub'].date()>dt and pd.notna(f.at[c,'book']) and f.at[c,'book']!=0:
                        pb=mc/float(f.at[c,'book'])
                        count['newBook']+=1
                        reason='此前市值与新披露归母净资产'
                else:
                    file=P/'equity-change'/(c+'.parquet')
                    mc=d.execute(f"""select (select c from {tab('bars')} where code='{c}' and dt='{t}')*
                       (select cast(body->>'capitalization' as double) from '{file.as_posix()}' where day<='{t}' and left(body->>'declarationDate',10)<='{t}' order by day desc limit 1)""").fetchone()[0]
                    count['newStock']+=1
                    reason='当日原价乘已公开股本，仅覆盖分母'
                detail.append([t,c,str(dt or t),reason,mc,pb,alt])
            a.append((c,mc,pb));b.append((c,mc,alt))
        coverage,ratio=summarize(a)
        _,lagged=summarize(b)
        assert ratio and lagged and idx[t]
        out[t]=dict(pb=ratio,coverage=coverage,priorPB=lagged,indexPB=idx[t],**count)
    pd.DataFrame(detail,columns='季度 代码 估值日 补证依据 市值 PB 最近原PB'.split()).to_csv(CACHE/'pb-details.csv',index=False,encoding='utf-8-sig')
    return out
if __name__=='__main__':
    d=connect()
    result=dict(div=build_div(d),quarters=build_pb(d))
    print(result['div'])
    for t,x in result['quarters'].items():print(t,*[round(x[k],4) for k in ['pb','priorPB','indexPB']])
    (CACHE/'repair.json').write_text(json.dumps(result,allow_nan=False),encoding='utf8')
