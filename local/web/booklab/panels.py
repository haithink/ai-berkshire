from common import *
from trend import weekly
from value import rank_value,market_gate
from bisect import bisect_right

def benchmarks(d):
    cols={}
    for code,n in [('000300','沪深300'),('000905','中证500'),('000922','中证红利'),('000985','中证全指'),('H30269','红利低波'),('930955','红利低波100')]:
        for k in (['price','total-return'] if code=='000300' else ['total-return']):
            s=d.execute(f"""select day,cast(body->>'close' as double) from '{P.as_posix()}/index/{k}/{code}.parquet' order by day""").fetchall()
            cols[n+('价格' if k=='price' else '全收益')]=dict(s)
    b=pd.DataFrame(cols).sort_index()
    last=d.execute(f"select max(dt) from {tab('bars')}").fetchone()[0].isoformat()
    return b.loc['2003':last]

def prep_daily(d,b,force=False):
    if (CACHE/'daily.parquet').exists() and not force:return
    log('daily')
    # Factors applied on event dates only. No future anchor in price series.
    d.execute(f"""copy (
    select code,dt,o,h,l,c,v,cf,lag(c) over w as prev,lag(v) over w as liquidity,
           product(coalesce(cf,1.0)) over w as adj
    from {tab('bars')} where c>0 and o>0 and v>0
    window w as(partition by code order by dt rows unbounded preceding)
    ) to '{CACHE.as_posix()}/daily.tmp' (format parquet,compression zstd)""")
    (CACHE/'daily.tmp').replace(CACHE/'daily.parquet')

def weekly_frame(d,b):
    cal=pd.DataFrame({'dt':pd.to_datetime(b.index)})
    cal['week']=cal.dt.dt.to_period('W-FRI').astype(str)
    cal['lastday']=cal.groupby('week').dt.transform('max')
    cal['cnt']=cal.groupby('week').dt.transform('size')
    if cal.dt.iloc[-1].weekday()<4:cal=cal[cal.week!=cal.week.iloc[-1]]
    dates=cal.lastday.drop_duplicates().dt.strftime('%Y-%m-%d').tolist()
    df=d.execute(f"""select code,strftime(lastday,'%Y-%m-%d') as endday,
      arg_max(c*adj,dt) as c,max(h*adj) as h,min(l*adj) as l,sum(v) as v
      from {tab('daily')} join cal using(dt) group by code,lastday having count(*)=max(cnt)""").df()
    return df,dates

def signals(d,b,window=30,vol=2,variant=False):
    log('weekly',window,vol)
    df,dates=weekly_frame(d,b)
    bench=b.loc[dates].iloc[:,0]
    codes=sorted(df.code.unique())
    entries={k:[] for k in dates}
    outputs=[]
    for i in range(0,len(codes),600):
        col=codes[i:i+600]
        x=df[df.code.isin(col)].set_index(['endday','code']).unstack()
        c,h,l,v=[x[k].reindex(index=dates,columns=col) for k in 'chlv']
        en,ex,rs,atr=weekly(c,h,l,v,bench,window,vol)
        ma=c.rolling(window).mean()
        slope=ma/ma.shift(4)-1
        stage=(c>ma)&(slope>.01)&(c.rolling(34).count()==34)
        vr=v/v.shift().rolling(4).mean()
        for a,j in zip(*np.where(en)):
            entries[dates[a]].append((col[j],float(rs.iat[a,j]),float(vr.iat[a,j]),float(slope.iat[a,j])))
        a,j=np.where((atr.notna()|ex|stage).values)
        outputs.append(pd.DataFrame(dict(code=np.array(col)[j],dt=np.array(dates)[a],atr=atr.values[a,j].astype('f'),sell=ex.values[a,j],stage=stage.values[a,j],rs=rs.values[a,j].astype('f'))))
    out=pd.concat(outputs,ignore_index=True)
    if variant:return entries,out
    d.execute(f"copy out to {tab('weeks')} (format parquet,compression zstd)")
    return {k:sorted(v,key=lambda x:(-x[1],x[0])) for k,v in entries.items()}

class Universe:
    def __init__(self,d):
        self.info=meta()
        self.hist={}
        for code,h in d.execute(f"select code,hist from {tab('profile')}").fetchall():
            rows=sorted(json.loads(h or '[]') or [],key=lambda r:r['date'])
            self.hist[code]=([r['date'][:10] for r in rows],[rows[0]['oldName']]+[r['newName'] for r in rows]) if rows else ([],[self.info[code][2]])
        for file in (OUT/'supplement').glob('names-*.json'):
            rows=sorted(json.loads(file.read_text(encoding='utf8')),key=lambda r:r['date'])
            if rows:
                self.hist[file.stem.split('-')[1]]=([r['date'][:10] for r in rows],[rows[0]['oldName']]+[r['newName'] for r in rows])
    def listed(self,c,day):
        i,r,_=self.info[c]
        return i<=day and (not r or day<r) and (not c.startswith(('9','8','4')) or day>='2021-11-15')
    def st(self,c,day):
        if c not in self.hist:return False
        t,n=self.hist[c]
        return 'ST' in str(n[bisect_right(t,day)]).upper().replace(' ','').replace('Ｓ','S').replace('Ｔ','T')

def generate_trend(force=False):
    d=connect()
    b=benchmarks(d)
    prep_daily(d,b,force)
    en=signals(d,b)
    (CACHE/'entry.json').write_text(json.dumps(en))
    log('entries',sum(map(len,en.values())))
if __name__=='__main__':generate_trend(True)
