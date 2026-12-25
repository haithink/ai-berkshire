"""Read-only, bounded public evidence from the local Lixinger archive."""
import hashlib,json,re,sqlite3
from contextlib import contextmanager
from functools import lru_cache
from datetime import date,datetime,timedelta
from decimal import Decimal as D
from pathlib import Path
from research import Issue

HOME=Path('D:/InvestmentData/Lixinger')
FS_KINDS=('fs','fs-core','fs-more-01','fs-more-02','fs-more-03','fs-more-04')
LOCK=__import__('threading').RLock()

def local_center():
    from data_center import center
    return center

@contextmanager
def connect(folder):
    path=folder/'index.sqlite3'
    if not path.is_file() or path.is_symlink():raise Issue('本地索引不可用。')
    db=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=5)
    db.row_factory=sqlite3.Row
    try:yield db
    finally:db.close()

def names():
    c=local_center();c.check()
    with connect(c.dir) as db:
        return {r['code']:r['name'] for r in db.execute('select code,name from companies')
                if re.fullmatch(r'(?:[036]\d{5}|920\d{3})',r['code'])}

def read(c,kind,code,limit,cutoff):
    if not re.fullmatch(r'(?:[036]\d{5}|920\d{3})',code) or limit>1600:raise Issue('本地读取参数无效。')
    path=c.parquet/kind/(code+'.parquet')
    if not path.is_file():return []
    if any(p.is_symlink() or p.is_junction() for p in (path,path.parent,c.parquet,c.dir)):
        raise Issue('本地数据路径异常。')
    with c.disk:
        raw=c.sql().execute("""select day,body from read_parquet(?) where day<=?
            order by day desc,pos limit ?""",[str(path),cutoff,limit]).fetchall()
    rows=[]
    for day,body in raw:
        r=json.loads(body,parse_float=D)
        if r.get('stockCode',code)!=code or r.get('currency','CNY')!='CNY':continue
        if any(str(r[k])[:10]>cutoff for k in ('reportDate','declarationDate') if r.get(k)):continue
        rows.append((day,r))
    return rows

def get(r,path):
    v=r.get('q')
    for key in path.split('.')+['t']:
        if not isinstance(v,dict):return None
        v=v.get(key)
    if isinstance(v,bool) or not isinstance(v,(int,float,D)):return None
    v=D(str(v))
    return v if v.is_finite() else None

def merge(a,b):
    for k,v in b.items():
        if k in a and isinstance(a[k],dict) and isinstance(v,dict):merge(a[k],v)
        elif k not in a:a[k]=v

def statements(c,code,cutoff):
    records={}
    for kind in FS_KINDS:
        for day,r in read(c,kind,code,64,cutoff):
            if not r.get('reportDate') or not r.get('reportType'):continue
            ident=(day,str(r['reportDate']),r['reportType'])
            if ident in records:merge(records[ident],r)
            else:records[ident]=r
    # Explicitly prefer the latest disclosed version of each period.
    out={}
    for (day,notice,typ),r in sorted(records.items(),key=lambda x:x[0][1]):
        out[day]=r
    return out

def report_rows(code):
    c=local_center();c.check();cutoff=str(date.today())
    paths=[c.parquet/k/(code+'.parquet') for k in (*FS_KINDS,'equity-change')]
    stamps=tuple(p.stat().st_mtime_ns if p.is_file() else 0 for p in paths)
    with LOCK:return _report_rows(c,code,cutoff,stamps)

@lru_cache(maxsize=64)
def _report_rows(c,code,cutoff,stamps):
    with connect(c.dir) as db:
        company=db.execute('select name,form from companies where code=?',(code,)).fetchone()
    if not company:return [],''
    with connect(c.dir) as db:
        stamps=[dict(r) for r in db.execute("""select kind,hi,stamp from inventory
            where code=? and kind in ('fs','fs-core')""",(code,))]
    fs=statements(c,code,cutoff)
    equity_changes=read(c,'equity-change',code,256,cutoff)
    financial=company['form']!='non_financial'
    org={'bank':'银行','insurance':'保险','security':'证券','other_financial':'其他金融'}.get(company['form'],'')
    out=[]
    for day,r in sorted(fs.items(),reverse=True):
        field=lambda k:get(r,k)
        revenue=field('ps.toi')
        if revenue is None:revenue=field('ps.oi')
        equity=field('bs.tetoshopc');np=field('ps.npatshaoehopc');ocf=field('cfs.ncffoa')
        shares=next((D(str(x['capitalization'])) for d,x in equity_changes
                     if d<=day and isinstance(x.get('capitalization'),(int,float,D))),None)
        if shares is None:shares=field('m.tsc')
        if shares is None:shares=field('bs.tsc')
        bps=field('m.tetoshopc_ps') if financial else equity/shares if shares and equity is not None else None
        ratio=lambda v:v*100 if v is not None else None
        out.append(dict(REPORT_DATE=day,REPORT_TYPE={'03':'一季报','06':'半年报','09':'三季报','12':'年报'}.get(day[5:7],'定期报告'),
            NOTICE_DATE=str(r['reportDate'])[:10],SECURITY_NAME_ABBR=company['name'],ORG_TYPE=org,
            TOTALOPERATEREVE=revenue,PARENTNETPROFIT=np,KCFJCXSYJLR=field('ps.npadnrpatoshaopc'),
            EPSJB=field('ps.beps'),ROEJQ=ratio(field('m.wroe')),XSMLL=None if financial else ratio(field('m.gp_m')),
            XSM=ratio(field('m.np_s_r')),ZCFZL=ratio(field('m.tl_ta_r')),NETCASH_OPERATE_PK=ocf,
            CAPEX=field('cfs.cpfpfiaolta'),TOTAL_SHARE=shares,BPS=bps,
            COVER=field('bs.icr'),CASH_RATIO=(ocf/field('ps.np') if field('ps.np') else None),
            TOTALOPERATEREVETZ=None,PARENTNETPROFITTZ=None,
            _source='理杏仁本地库',_cutoff=cutoff,
            _downloadedAt=max((s['stamp'] for s in stamps),default='未知'),
            _requestedThrough=max((s['hi'] for s in stamps),default='未知')))
    by={r['REPORT_DATE']:r for r in out}
    for r in out:
        old=by.get(str(int(r['REPORT_DATE'][:4])-1)+r['REPORT_DATE'][4:])
        for key,source in [('TOTALOPERATEREVETZ','TOTALOPERATEREVE'),('PARENTNETPROFITTZ','PARENTNETPROFIT')]:
            if old and old[source] is not None and old[source]>0 and r[source] is not None:
                r[key]=(r[source]/old[source]-1)*100
    return out,org

def annual(code):
    reports,org=report_rows(code);rows=[]
    for r in reports:
        if not r['REPORT_DATE'].endswith('12-31'):continue
        row=dict(year=int(r['REPORT_DATE'][:4]))
        for key,source in dict(revenue='TOTALOPERATEREVE',profit='PARENTNETPROFIT',eps='EPSJB',roe='ROEJQ',
             gross='XSMLL',net='XSM',debt='ZCFZL',ocf='NETCASH_OPERATE_PK',shares='TOTAL_SHARE',
             cover='COVER',cashRatio='CASH_RATIO',revYoY='TOTALOPERATEREVETZ',profitYoY='PARENTNETPROFITTZ').items():
            row[key]=r[source]
        row['fcf']=r['NETCASH_OPERATE_PK']-r['CAPEX'] if None not in (r['NETCASH_OPERATE_PK'],r['CAPEX']) else None
        for key in ('revenue','profit','ocf','fcf'):
            if row[key] is not None:row[key]/=D('1e8')
        rows.append(row)
    return rows[:10],org

def history(code):
    c=local_center();c.check();today=str(date.today())
    kind='fundamental' if (c.parquet/'fundamental'/(code+'.parquet')).is_file() else 'value-core'
    path=c.parquet/kind/(code+'.parquet')
    stamp=path.stat().st_mtime_ns if path.is_file() else 0
    with LOCK:return _history(c,code,today,kind,stamp)

@lru_cache(maxsize=64)
def _history(c,code,today,kind,stamp):
    rows=read(c,kind,code,1400,today)
    return {date.fromisoformat(day):D(str(r['pe_ttm'])) if r.get('pe_ttm') is not None else None for day,r in rows}

def available_pdf(p):
    """Only yield hash-verified archived full reports for this issuer and period."""
    c=local_center();c.check()
    kind={'03':'第一季度报告','06':'半年度报告','09':'第三季度报告','12':'年度报告'}[p['period'][5:7]]
    with connect(c.dir) as db:
        rows=db.execute("""select code,day,title,url,filename,bytes,sha from pdf_queue
            where code=? and bytes>0 and day>? and day<=? order by day desc limit 80""",
            (p['code'],p['period'],p['date'])).fetchall()
    for r in rows:
        title=re.sub(r'\s+','',r['title'])
        if p['period'][:4]+'年'+kind not in title or re.search('摘要|英文|取消|H股|签字|盖章',title):continue
        rel=Path(r['filename'])
        if rel.is_absolute() or len(rel.parts)!=3 or rel.parts[:2]!=('Filings',p['code']):continue
        path=c.dir/rel
        if not path.is_file() or path.stat().st_size!=r['bytes'] or r['bytes']>24*1024*1024:continue
        if any(x.is_symlink() or x.is_junction() for x in (path,path.parent,path.parent.parent)):continue
        data=path.read_bytes()
        if hashlib.sha256(data).hexdigest()!=r['sha'] or not data.startswith(b'%PDF-') or b'%%EOF' not in data[-4096:]:continue
        yield dict(title=r['title'],date=r['day'],url=r['url'],summary='理杏仁本地公告索引，原文已缓存并核对哈希。'),data
