"""Second pass. Freeze the stock list, metric layout and price base of this backfill."""
from datetime import date,timedelta
from pathlib import Path
import json
import lxr_api as api
import lxr_index as indices
from research import Issue

SCHEMA="""
create table if not exists expansion_requires(job integer primary key);
create table if not exists expansion_jobs(job integer primary key,kind text unique);
create table if not exists expansion_stocks(code text primary key,form text,ipo text,retired text,body text);
create table if not exists expansion_pages(job integer primary key,total integer,received integer);
"""
CAT=json.loads(Path(__file__).with_name('lxr_fields.json').read_text('utf8'))
NF='non_financial'
NAMES={'retired-list':'退市 A 股名单','fs-core':'财务报表 · 金融及退市股','value-core':'基本面估值 · 金融及退市股'}
PLAN={}
def group(form,kind,metrics):
    if metrics:PLAN.setdefault(kind,{})[form]=metrics

def groups(form,key,label,metrics,n):
    for i in range(0,len(metrics),n):
        name=key+'-'+str(1+i//n).zfill(2)
        NAMES[name]=label+' · '+str(1+i//n)
        group(form,name,metrics[i:i+n])

for form,cat in CAT.items():
    fields=cat['fields']
    base=[m for m in api.METRICS['fs'] if m[2:-2] in fields]
    if form!=NF:
        base+=['q.'+m+'.t' for m in fields if m.startswith('m.') and 'q.'+m+'.t' not in base]
    group(form,'fs-core',base)
    extra=['q.'+m+'.t' for m in fields if 'q.'+m+'.t' not in base]
    groups(form,'fs-more','财报科目扩充',extra,112)
    flows='ps.toi ps.oi ps.op ps.np ps.npatshaoehopc ps.npadnrpatoshaopc ps.beps ps.oc ps.se ps.ae ps.rade ps.fe cfs.ncffoa cfs.ncffia cfs.ncfffa cfs.cpfpfiaolta'.split()
    changes=['q.'+m+'.'+k for m in flows if m in fields for k in ('t_y2y','c','c_y2y','c_c2c','ttm','ttm_y2y','ttm_c2c')]
    changes+=['q.'+m+'.'+k for m in ('bs.ta','bs.tl','bs.tetoshopc','bs.ar','bs.i','bs.cabb') if m in fields for k in ('t_y2y','t_c2c')]
    groups(form,'fs-change','核心财报同比、单季、环比与 TTM',changes,128)
    core=api.METRICS['fundamental'] if form==NF else cat['values']
    group(form,'value-core',core)
    stats=[m+'.'+period+'.'+key for key in ('cvpos','q2v','q5v','q8v','minv','maxv','avgv','maxpv')
           for m in cat['stats'] for period in ('y5','y10','fs','y3','y1','y20')]
    groups(form,'value-more','估值及历史统计',[m for m in cat['values']+stats if m not in core],36)
PRICE={'price-fc':'fc_rights','price-bc':'bc_rights','price-lxr':'lxr_fc_rights','retired-price':'ex_rights'}
HISTORY={'history-industries':'industries','history-indices':'indices'}
NAMES.update({'price-fc':'前复权日线','price-bc':'后复权日线','price-lxr':'理杏仁前复权日线',
              'risk-60':'60 日波动率','risk-120':'120 日波动率','risk-250':'250 日波动率',
              'retired-price':'退市股不复权日线','history-industries':'历年末所属行业','history-indices':'历年末所属指数'})
# Each series is an independent Parquet namespace, including the financial-company core.
ORDER=['retired-list','fs-core','value-core','fs-change-01','fs-more-01','value-more-01','price-fc','price-bc',
       'price-lxr','risk-60','risk-120','risk-250','retired-price']
ORDER.extend(k for k in NAMES if k not in ORDER)
NAMES['archive-pdf']='公告 PDF · 持仓近五年（上限 10 GB）'
ALL={**api.DATASETS,**NAMES,**indices.NAMES}

def blocked(db):
    return bool(db.execute("""select 1 from expansion_requires r left join jobs j on j.id=r.job
        where j.id is null or j.state!='done' or j.completed!=j.total
        or exists(select 1 from batch_gaps g where g.job=r.job)
        or exists(select 1 from parts p where p.job=r.job and state='todo') limit 1""").fetchone())

def allow(db,job):
    if db.execute("select 1 from expansion_jobs where job=?",(job,)).fetchone() and blocked(db):
        raise Issue('第二轮等待第一轮所有批次完成并清除缺口。')

def windows(kind,stock,lower,upper):
    code,form,ipo,retired=stock
    if kind=='retired-price' and not retired:return
    if kind in PLAN:
        if form not in PLAN[kind]:return
        if kind in ('fs-core','value-core') and form==NF and not retired:return
    start=max(lower,date.fromisoformat(ipo)-timedelta(days=1830 if kind.startswith('fs-') else 0))
    end=min(upper,date.fromisoformat(retired)) if retired else upper
    if kind in HISTORY:
        for y in range(end.year,start.year-1,-1):
            day=date(y,12,31)
            if start<=day<=end:yield code,str(day),str(day)
        return
    while end>=start:
        left=max(start,end-timedelta(days=9*365-1))
        yield code,str(left),str(end)
        end=left-timedelta(days=1)

def populate(db,job,kind,stocks,lo,hi):
    count=db.execute('select total from jobs where id=?',(job,)).fetchone()[0]
    parts=[p for stock in stocks for p in windows(kind,stock,lo,hi)]
    parts.sort(key=lambda p:p[2],reverse=True)
    db.executemany('insert into parts(job,seq,code,lo,hi) values(?,?,?,?,?)',
                   ((job,n,*p) for n,p in enumerate(parts,count)))
    db.execute('update jobs set total=total+? where id=?',(len(parts),job))

def schedule(db,required,lo,hi):
    """Single installation transaction, called once while the service is stopped."""
    if db.execute("select 1 from expansion_jobs").fetchone():raise Issue('第二轮已存在。')
    if not required or not all(db.execute("select 1 from jobs where id=?",(i,)).fetchone() for i in required):
        raise Issue('缺少第一轮计划。')
    db.executemany('insert into expansion_requires values(?)',[(i,) for i in required])
    stocks=[]
    for code,form,ipo in db.execute("select code,form,json_extract(body,'$.ipoDate') from companies order by code"):
        if ipo and api.data_day(ipo)<=str(hi):
            if form not in CAT:raise Issue('未知财报类型。')
            stocks.append((code,form,api.data_day(ipo),''))
    if not stocks:raise Issue('名单为空。')
    db.executemany('insert into expansion_stocks values(?,?,?,?,null)',stocks)
    ids=[]
    for kind in ORDER:
        job=db.execute("""insert into jobs(kind,created,state,mode,lo,hi,total)
            values(?,?,'queued','expansion',?,?,0)""",(kind,api.now(),str(lo),str(hi))).lastrowid
        ids.append(job)
        db.execute('insert into expansion_jobs values(?,?)',(job,kind))
        if kind=='retired-list':
            db.execute("insert into parts(job,seq,code,lo,hi) values(?,0,'','','')",(job,))
            db.execute("update jobs set total=1 where id=?",(job,))
        else:populate(db,job,kind,stocks,lo,hi)
    return ids

def directory(db,job,seq,reply):
    total=reply.get('total')
    rows=reply['data']
    if type(total)!=int or not 0<total<50000 or len(rows)!=min(500,total-seq*500):
        raise api.BatchIssue('退市名单分页不完整。')
    if seq==0:
        pages=(total+499)//500
        db.execute('insert into expansion_pages values(?,?,0)',(job,total))
        db.execute('update jobs set total=? where id=?',(pages,job))
        db.executemany("insert into parts(job,seq,code,lo,hi) values(?,?,'','','')",[(job,i) for i in range(1,pages)])
    if db.execute('select total from expansion_pages where job=?',(job,)).fetchone()[0]!=total:
        raise api.BatchIssue('退市名单分页总数变化。')
    for r in rows:
        if r.get('market')!='a':continue
        code,form=r.get('stockCode',''),r.get('fsTableType')
        if not api.CODE.fullmatch(code):raise api.BatchIssue('退市名单代码无效。')
        end=r.get('delistedDate')
        if not end or not r.get('ipoDate') or form not in CAT or db.execute('select 1 from expansion_stocks where code=?',(code,)).fetchone():
            db.execute('update jobs set skipped=skipped+1 where id=?',(job,))
            continue
        db.execute('insert into expansion_stocks values(?,?,?,?,?)',
                   (code,form,api.data_day(r['ipoDate']),api.data_day(end),json.dumps(r,ensure_ascii=False)))
    db.execute('update expansion_pages set received=received+? where job=?',(len(rows),job))
    if db.execute('select received from expansion_pages where job=?',(job,)).fetchone()[0]==total:
        stocks=db.execute("select code,form,ipo,retired from expansion_stocks where retired!=''").fetchall()
        if not stocks:raise api.BatchIssue('没有可识别的已退市 A 股。')
        for jid,kind,lo,hi,state in db.execute("""select id,kind,lo,hi,state from jobs
                where id in (select job from expansion_jobs) and id!=? and kind!='archive-pdf'""",(job,)).fetchall():
            if state=='queued':
                populate(db,jid,kind,stocks,date.fromisoformat(lo),date.fromisoformat(hi))

def request(kind,part,form,ipo,upper):
    code,lo,hi=part['code'],part['lo'],part['hi']
    if kind=='retired-list':return 'company',dict(includeDelisted=True,isDeListed=True,pageIndex=part['seq'])
    if not api.CODE.fullmatch(code):raise Issue('未知证券。')
    if kind in PLAN:
        endpoint=('fs' if kind.startswith('fs-') else 'fundamental')+'/'+form
        metrics=[m for m in PLAN[kind][form] if not (m.startswith('dyr.') and m.endswith('.maxpv'))]
        return endpoint,dict(stockCodes=[code],startDate=lo,endDate=hi,metricsList=metrics)
    if kind in PRICE:
        params=dict(stockCode=code,startDate=lo,endDate=hi,type=PRICE[kind])
        if kind in ('price-fc','price-lxr'):params['adjustForwardDate']=str(date.fromisoformat(upper)+timedelta(days=1))
        if kind=='price-bc':params['adjustBackwardDate']=ipo
        return 'candlestick',params
    if kind in HISTORY:return HISTORY[kind],dict(stockCode=code,date=hi)
    if kind.startswith('risk-'):
        return 'volatility',dict(stockCode=code,startDate=lo,endDate=hi,volatilityDays=int(kind.split('-')[1]))
    raise Issue('未知扩充类型。')
