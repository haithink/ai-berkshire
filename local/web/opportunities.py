"""Read-only screening of existing market summaries and index snapshots. No model calls."""
from contextlib import closing
from datetime import datetime, date, timedelta, timezone
from pathlib import Path
import json, math, re, sqlite3, threading, time
import duckdb

HOUSE=Path('D:/InvestmentData')
INDEX=HOUSE/'Lixinger'
STOCKS=HOUSE/'MarketResearch/research.sqlite3'
BJT=timezone(timedelta(hours=8))
_guard=threading.Lock()
_cache={}
def ro(path):
    return closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=3))
def valid(x):
    return type(x) in (int,float) and math.isfinite(x)
def fresh(day,now,lag=7):
    try:return 0<=(now-date.fromisoformat(day)).days<=lag
    except (TypeError,ValueError):return False
def year5(day):
    return day.replace(year=day.year-5,day=28 if day.month==2 and day.day==29 else day.day)
def stock_ok(x,day):
    required='price margin negative rank pe pb roe5 earnChange divYield profitYears divYears risks missing'.split()
    if not all(valid(x.get(k)) for k in required):return False
    v=x.get('values')
    return (bool(re.fullmatch(r'\d{6}',x.get('code',''))) and x.get('exchange') in ['sh','sz','bj']
        and not re.search(r'^(?:S|XD|XR|DR)?\*?ST|退市|退$',re.sub(r'\s','',x.get('name','')).upper())
        and x.get('day')==day and x.get('basis') in ('PE','PB') and 0<=x['rank']<=20
        and x['price']>0 and x['pe']>0 and x['pb']>0 and x['divYield']>0
        and isinstance(v,list) and len(v)==3 and all(valid(z) for z in v) and 0<v[0]<v[1]<v[2]
        and x['margin']>=20 and x['price']<=v[1]*.8+1e-9 and x['profitYears']>=5
        and x['divYears']>=3 and x['roe5']>=8 and x['earnChange']>=-20
        and x['risks']==x['missing']==0 and x.get('confidence')=='中等')
def stocks(now):
    with ro(STOCKS) as db:
        db.execute('begin')
        # Use the prevailing market date so a partial update cannot mix pricing days.
        stamp,n=db.execute("""select json_extract(summary,'$.day') d,count(*) n from stocks
           where active=1 group by d order by n desc,d desc limit 1""").fetchone()
        total=db.execute("select count(*) from stocks where active=1").fetchone()[0]
        if not fresh(stamp,now) or n<total*.75:
            return dict(day=stamp,total=total,rows=[],error='个股报价超过 7 天或同日覆盖不足 75%，暂停筛选。')
        seen=date.fromisoformat(stamp)
        rows=[]
        query="""select s.summary, s.facts, b.state, b.report from stocks s left join briefs b
         on s.code=b.code and b.version=json_extract(s.summary,'$.version')
         where s.active=1 and json_extract(s.summary,'$.margin')>=20
         and json_extract(s.summary,'$.rank')<=20"""
        for data,doc,state,report in db.execute(query):
            x=json.loads(data)
            if not stock_ok(x,stamp):continue
            f=json.loads(doc)
            if not (f.get('ipo') and f['ipo']<=str(year5(seen)) and fresh(f.get('history'),seen)
                    and fresh(x.get('period'),now,200) and (f.get('days') or 0)>=1050):continue
            b=json.loads(report) if state=='done' and report else {}
            r={k:x[k] for k in 'name code sector price rank basis divYield margin values roe5 earnChange profitYears divYears pe pb period'.split()}
            r.update(red=x['divYears']>=5 and x['divYield']>=3,
                     focus=f.get('focus',''),state=state,score=b.get('score'),gaps=len(b.get('gaps') or []),
                     note=re.sub(r'\[[A-Za-z]\d+\]|\*','',str(b.get('final') or '').split('\n')[0])[:260])
            rows.append(r)
        return dict(day=stamp,total=total,same=n,rows=sorted(rows,key=lambda r:-r['margin']))
def etf(f):
    title=str(f.get('shortName') or '').upper()
    name=title+' '+str(f.get('name') or '').upper()
    return ('ETF' in title and f.get('exchange') in ('sh','sz') and f.get('exchangeType')=='exchange_traded'
       and f.get('areaCode')=='cn' and re.fullmatch(r'\d{6}',f.get('stockCode',''))
       and not re.search('增强|联接|连接|LOF|杠杆|反向',name))
def index_data(now):
    with ro(INDEX/'index.sqlite3') as db:
        catalog={k:json.loads(v) for k,v in db.execute('select code,body from index_directory')}
    base=(INDEX/'Parquet/index').as_posix()
    with closing(duckdb.connect(config={'threads':3,'memory_limit':'768MB'})) as con:
        files=base+'/fundamental/*.parquet'
        stamp=con.execute("""select max(day) d from read_parquet(?) where day<=?
           group by filename""",[files,str(now)]).fetchall()
        from collections import Counter
        day=Counter(a[0] for a in stamp if a[0]).most_common(1)[0][0]
        if not fresh(day,now):
            return dict(day=day,total=len(catalog),rows=[],error='指数估值已超过 7 天，请先更新理杏仁数据。')
        cutoff=str(year5(date.fromisoformat(day)))
        maps={}
        for raw, in con.execute("""select body from read_parquet(?) where day<=? qualify
                row_number() over(partition by filename order by day desc)=1""",[base+'/tracking-fund/*.parquet',str(now)]).fetchall():
            r=json.loads(raw)
            if not fresh(r.get('snapshotDate'),now):continue
            group={}
            for x in r.get('funds') or []:
                if not etf(x):continue
                c=x['stockCode'];v=x.get('assetScale')
                group[c]=[c,x['shortName'],round(v/1e8,6) if valid(v) and v>0 else None]
            if group:maps[r['indexCode']]=(r['snapshotDate'],list(group.values()))
        if not maps:return dict(day=day,total=len(catalog),rows=[],error='缺少 7 天内有效的场内 ETF 对应关系。')
        # Compare all three factors using the same valid positive observations.
        sql="""with input as (
          select regexp_extract(replace(filename,chr(92),'/'),'([^/]+)[.]parquet$',1) i,day,
           json_extract_string(body,['pe_ttm.mcw','pb.mcw','dyr.mcw']) vals
          from read_parquet(?) where day>? and day<=?
        ), base as (
          select i,day,try_cast(vals[1] as double) pe,try_cast(vals[2] as double) pb,
                 try_cast(vals[3] as double) dy from input
        ), clean as (
          select * from base where pe>0 and pb>0 and dy>0 and isfinite(pe) and isfinite(pb) and isfinite(dy)
        ), last as (select * from clean where day=?)
        select a.i,min(a.day),count(*),b.pe,b.pb,b.dy,
            count(*) filter(where a.pe<=b.pe),count(*) filter(where a.pb<=b.pb),
            count(*) filter(where a.dy<=b.dy)
        from clean a join last b using(i)
        group by a.i,b.pe,b.pb,b.dy having count(*)=count(distinct a.day)"""
        data=con.execute(sql,[files,cutoff,day,day]).fetchall()
    rows=[]; earliest=str(date.fromisoformat(cutoff)+timedelta(days=15))
    for i,start,n,pe,pb,dy,pr,br,dr in data:
        info=catalog.get(i,{})
        if i not in maps or not info.get('launchDate') or info['launchDate'][:10]>cutoff or start>earliest or n<1050:continue
        stamp,fs=maps[i]
        name={'000015':'上证红利','000922':'中证红利'}.get(i,info['name'])
        fracs=[100*k/n for k in (pr,br,dr)]
        score=100*(pr+br+n-dr)/(3*n)
        rows.append(dict(code=i,name=name,red=bool(re.search('红利|股息',name)),pe=pe,pb=pb,dy=dy*100,
                         ranks=fracs,score=score,obs=n,asof=stamp,etfs=sorted(fs,key=lambda f:-(f[2] or 0))))
    if not rows:raise ValueError('no valid index history')
    return dict(day=day,total=len(catalog),covered=len(rows),mapped=len(maps),fundDay=max(t['asof'] for t in rows),
                rows=sorted(rows,key=lambda v:(v['score'],v['code'])))
def snapshot(force=False):
    now=datetime.now(BJT).date()
    result={'asof':str(now)}
    with _guard:
        for k,build,ttl in [('stocks',stocks,60),('indices',index_data,300)]:
            last=_cache.get(k)
            if last and not force and last[0]==now and time.monotonic()-last[1]<ttl:
                result[k]=last[2];continue
            try:
                r=build(now)
                _cache[k]=now,time.monotonic(),r
                result[k]=r
            except (OSError,sqlite3.Error,ValueError,TypeError,KeyError,IndexError,AttributeError,duckdb.Error):
                _cache.pop(k,None)
                result[k]=dict(rows=[],error=('全市场研究库' if k=='stocks' else '理杏仁指数库')+'暂不可读，请检查本地数据后重试。')
    return result
