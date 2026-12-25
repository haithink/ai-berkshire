"""Mainland index archive. Shares the stock downloader's queue and rolling rate limits."""
from datetime import date,timedelta
from pathlib import Path
import calendar,json,math,re
import lxr_api as api
from research import Issue

SCHEMA="""
create table if not exists index_directory(code text primary key,name text,form text,body text,stamp text);
create table if not exists index_campaigns(id integer primary key,created text,lo text,hi text,planned integer default 0);
create table if not exists index_jobs(job integer primary key,campaign integer,kind text);
create table if not exists index_request_failures(kind text,code text,signature text,message text,stamp text,
 primary key(kind,code,signature));
"""
FIELDS=json.loads(Path(__file__).with_name('lxr_index_fields.json').read_text('utf8'))
CODE=re.compile(r'[A-Z0-9]{5,12}')
# Constituents can include US-listed Chinese companies with short tickers such as BZ and PDD.
MEMBER_CODE=re.compile(r'(?=.{1,12}\Z)[A-Z0-9]+(?:[.-][A-Z0-9]+)*')
PRIORITY=['980022','399673','399006','000300','000905','000852','000016']
BASE=['cp','r_cp','cpc','r_cpc','cpa','tv','ta','to_r','mc','mc_om','cmc','ecmc',
      'fpa','fra','fnpa','fb','ssa','sra','snsa','sb','ha_shm','mm_nba','fet_as_ma','fet_snif_ma','launchDate']
VALUES=[m+'.'+t for m in ['pe_ttm','pb','ps_ttm','dyr'] for t in ['mcw','ew','ewpvo','avg','median']]
CORE=['cp','pe_ttm.mcw','pb.mcw','ps_ttm.mcw','dyr.mcw','mc','r_cp','ta','tv','to_r']+[
 m+'.'+g+'.mcw.cvpos' for m in ['pe_ttm','pb','ps_ttm','dyr'] for g in ['y1','y3','y5','y10','fs']]
# /dyr/.../maxpv is advertised but reproducibly fails on the official server (500).
UNAVAILABLE=[m+'.'+g+'.'+t+'.maxpv' for m in ['dyr'] for g in ['fs','y20','y10','y5','y3','y1']
             for t in ['mcw','ew','ewpvo','avg','median']]
STATS=[m+'.'+g+'.'+t+'.'+s
 for m in ['pe_ttm','pb','ps_ttm','dyr'] for g in ['fs','y20','y10','y5','y3','y1']
 for t in ['mcw','ew','ewpvo','avg','median']
 for s in ['cv','cvpos','minv','maxv','maxpv','q5v','q8v','q2v','avgv']
 if m+'.'+g+'.'+t+'.'+s not in UNAVAILABLE]
NAMES={'index-list':'指数 · 基础信息','index-fundamental':'指数 · 核心估值及历史分位',
 'index-price':'指数 · 日 K 线','index-total-return':'指数 · 全收益日 K 线',
 'index-constituents':'指数 · 当前及历史月末样本','index-weightings':'指数 · 样本权重序列',
 'index-tracking-fund':'指数 · 跟踪基金','index-hot':'指数 · 收益率快照',
 'index-mutual-market':'指数 · 互联互通','index-margin':'指数 · 融资融券'}
METRICS={'index-fundamental':CORE}
remaining=[m for m in BASE+VALUES+STATS if m not in CORE]
for i in range(0,len(remaining),36):
 key='index-value-'+str(1+i//36).zfill(2)
 NAMES[key]='指数 · 估值指标扩充 '+str(1+i//36)
 METRICS[key]=remaining[i:i+36]
FS={}
FS_CORE='bs.ta bs.tl bs.tetoshopc bs.tsc ps.toi ps.op ps.np ps.npatoshopc ps.npadnrpatoshaopc cfs.ncffoa cfs.ncffia cfs.ncfffa cfs.cpfpfiaolta m.roe m.roa m.tl_ta_r'.split()
for form,fields in FIELDS.items():
 ordered=[k for k in FS_CORE if k in fields]+[k for k in fields if k not in FS_CORE]
 for i in range(0,len(ordered),96):
  key='index-fs-'+str(1+i//96).zfill(2)
  NAMES[key]='指数 · 财报科目 '+str(1+i//96)
  FS.setdefault(key,{})[form]=['q.'+m+'.t' for m in ordered[i:i+96]]
 changes=['q.'+m+'.'+op for m in ['ps.toi','ps.npatoshopc','ps.npadnrpatoshaopc','cfs.ncffoa']
          if m in fields for op in ['t_y2y','c','c_y2y','ttm','ttm_y2y']]
 FS.setdefault('index-fs-change',{})[form]=changes
NAMES['index-fs-change']='指数 · 财报同比、单季及 TTM'
for gran in ['m','q','hy','y1','y3','y5','y10','fs']:
 NAMES['index-drawdown-'+gran]='指数 · 回撤 '+gran
for n in [20,60,120,250]:NAMES['index-volatility-'+str(n)]='指数 · '+str(n)+' 日波动率'
ORDER=['index-list','index-fundamental','index-price','index-total-return','index-tracking-fund',
       'index-fs-01','index-hot','index-constituents','index-weightings','index-mutual-market','index-margin']
ORDER += [k for k in NAMES if k not in ORDER]
LIVE={'index-tracking-fund','index-hot'}
DISCLAIMER='样本名单为当前及历史月末请求快照，未覆盖每一次临时调样。权重按接口原样保存，月末完整度及非月末前十大限制以来源为准。'

# Adapted from a DeepSeek standalone subtask and independently tested locally.
def history_windows(lo,hi,days=3285):
 if type(days)!=int or days<=0 or lo>hi:raise ValueError('invalid date range')
 result=[];end=hi
 while end>=lo:
  start=max(lo,end-timedelta(days=days-1))
  result.append((start,end));end=start-timedelta(days=1)
 return result

def month_ends(lo,hi):
 if lo>hi:raise ValueError('invalid date range')
 out=[];d=lo
 while d<=hi:
  eom=date(d.year,d.month,calendar.monthrange(d.year,d.month)[1])
  if eom>hi:break
  out.append(eom);d=eom+timedelta(days=1)
 if hi not in out:out.append(hi)
 return sorted(set(out),reverse=True)

def route(kind,part,form=''):
 b=dict(startDate=part['lo'],endDate=part['hi'])
 code=part['code']
 if kind=='index-list':return 'index',{}
 if not CODE.fullmatch(code):raise Issue('指数代码无效。')
 if kind in METRICS:return 'index/fundamental',dict(b,stockCodes=[code],metricsList=METRICS[kind])
 if kind in FS:return 'index/fs/'+form,dict(b,stockCodes=[code],metricsList=FS[kind][form])
 if kind=='index-constituents':return 'index/constituents',dict(stockCodes=[code],date=part['hi'])
 if kind=='index-tracking-fund':return 'index/tracking-fund',dict(stockCode=code)
 if kind=='index-hot':return 'index/hot/cp',dict(stockCodes=[code])
 b['stockCode']=code
 if kind in ['index-price','index-total-return']:
  return 'index/candlestick',dict(b,type='normal' if kind=='index-price' else 'total_return')
 if kind=='index-weightings':return 'index/constituent-weightings',b
 if kind=='index-mutual-market':return 'index/mutual-market',b
 if kind=='index-margin':return 'index/margin-trading-and-securities-lending',b
 if kind.startswith('index-drawdown-'):return 'index/drawdown',dict(b,granularity=kind.removeprefix('index-drawdown-'))
 if kind.startswith('index-volatility-'):return 'index/volatility',dict(b,volatilityDays=int(kind.split('-')[-1]))
 raise Issue('未知指数类型。')

def plan(c,db,b):
 lo,hi=api.iso(b.get('lo','1990-01-01')),api.iso(b.get('hi',str(api.today()-timedelta(days=1))))
 if not date(1990,1,1)<=lo<=hi<api.today():raise Issue('指数回填截止日需早于今天。')
 if db.execute("select 1 from jobs where state in ('running','queued','paused') limit 1").fetchone():
  raise Issue('请先完成当前队列。')
 if db.execute('select 1 from index_campaigns').fetchone():raise Issue('指数首次下载计划已存在，请从已有断点继续。')
 cid=db.execute('insert into index_campaigns(created,lo,hi) values(?,?,?)',(api.now(),str(lo),str(hi))).lastrowid
 ids=[]
 for k in ORDER:
  jid=db.execute("""insert into jobs(kind,created,state,mode,lo,hi,total)
        values(?,?,'queued','index',?,?,?)""",(k,api.now(),str(lo),str(hi),int(k=='index-list'))).lastrowid
  ids.append(jid)
  db.execute('insert into index_jobs values(?,?,?)',(jid,cid,k))
  if k=='index-list':db.execute('insert into parts(job,seq,code,lo,hi) values(?,0,?,?,?)',(jid,'',str(lo),str(hi)))
 return dict(id=ids[0],chain=ids[1:],jobs=len(ids),message='指数计划已建立，目录验证完成后自动分批。')


def plan_kind(c,db,b):
 kind=b['kind'];mode=b.get('mode','range')
 if mode not in ('range','update'):raise Issue('指数下载方式无效。')
 lo,hi=api.iso(b.get('lo')),api.iso(b.get('hi'))
 if not date(1990,1,1)<=lo<=hi<=api.today():raise Issue('指数日期范围无效。')
 if kind=='index-list':
  units=[('',str(lo),str(hi))]
 else:
  rows=[dict(x) for x in db.execute('select code,form,body from index_directory')]
  available={r['code']:r for r in rows}
  codes=list(available) if b.get('all') is True else sorted(set(re.findall(r'[^,，、\s]+',str(b.get('codes','')))))
  if not codes or any(code not in available for code in codes):raise Issue('请先下载指数名单并输入其中的指数代码。')
  units=[]
  for code in codes:
   r=available[code]
   if kind in FS and r['form'] not in FS[kind]:continue
   start=lo
   inv=db.execute('select hi,n from inventory where kind=? and code=?',(kind,code)).fetchone()
   if mode=='update' and inv:
    if inv['n'] and not c.file(kind,code).is_file():raise Issue('指数历史文件缺失。')
    start=max(lo,api.iso(inv['hi'])-timedelta(days=400 if kind in FS else 10))
   if kind in LIVE:windows=[(hi,hi)]
   elif kind=='index-constituents':windows=[(d,d) for d in month_ends(start,hi)]
   else:windows=history_windows(start,hi,365 if kind=='index-weightings' else 3285)
   units.extend((code,str(a),str(z)) for a,z in windows)
 if not units:raise Issue('当前指数无适用的下载批次。')
 jid=db.execute("""insert into jobs(kind,created,state,mode,lo,hi,total) values(?,?,'queued',?,?,?,?)""",
                (kind,api.now(),mode,str(lo),str(hi),len(units))).lastrowid
 db.executemany('insert into parts(job,seq,code,lo,hi) values(?,?,?,?,?)',
                [(jid,i,*row) for i,row in enumerate(units)])
 return dict(id=jid,total=len(units),skipped=0)

def directory(db,part,reply):
 rows=reply['data']
 if not rows or (isinstance(reply.get('total'),int) and reply['total']!=len(rows)):
  raise api.BatchIssue('指数名单不完整。')
 codes=set()
 for r in rows:
  code=r.get('stockCode')
  if not isinstance(code,str) or not CODE.fullmatch(code) or code in codes or not r.get('name') or r.get('areaCode')!='cn':
   raise api.BatchIssue('指数名单格式异常或代码重复。')
  codes.add(code)
 # Never touch the stock directory.
 db.execute('delete from index_directory')
 db.executemany('insert into index_directory values(?,?,?,?,?)',
    [(r['stockCode'],r['name'],r.get('fsTableType',''),json.dumps(r,ensure_ascii=False),api.now()) for r in rows])
 campaign=db.execute('select campaign from index_jobs where job=?',(part['job'],)).fetchone()
 if not campaign:return
 campaign=db.execute('select * from index_campaigns where id=?',(campaign[0],)).fetchone()
 if campaign['planned']:return
 lo,hi=api.iso(campaign['lo']),api.iso(campaign['hi'])
 from lxr_recovery import note
 ordered=sorted(rows,key=lambda r:(PRIORITY.index(r['stockCode']) if r['stockCode'] in PRIORITY else 99,r['stockCode']))
 for job,kind in db.execute('select job,kind from index_jobs where campaign=? and kind!=?',
                            (campaign['id'],'index-list')).fetchall():
  units=[]
  for r in ordered:
   code,form=r['stockCode'],r.get('fsTableType','')
   if kind in FS and form not in FS[kind]:continue
   if kind in LIVE:windows=[(hi,hi)]
   elif kind=='index-constituents':
    launch=api.iso(r['launchDate'][:10]) if r.get('launchDate') else lo
    start=max(lo,launch)
    windows=[(d,d) for d in month_ends(start,hi)] if start<=hi else []
   else:windows=history_windows(lo,hi,365 if kind=='index-weightings' else 3285)
   units.extend((code,str(a),str(z)) for a,z in windows)
  db.executemany('insert into parts(job,seq,code,lo,hi) values(?,?,?,?,?)',
                 [(job,i,*u) for i,u in enumerate(units)])
  db.execute("update jobs set total=?,state=case when ?=0 then 'done' else state end where id=?",
              (len(units),len(units),job))
  note(db,job,'指数下载口径',dict(lower=str(lo),upper=str(hi),note=DISCLAIMER,
        snapshot='按实际取数日存储' if kind in LIVE else '按请求日或原始记录日期存储'))
  if kind=='index-fundamental':
   note(db,job,'不支持的指标 · 指数股息率统计',dict(fields=UNAVAILABLE,
        reason='股息率 maxpv 统计项在官方接口重复返回500，已从下载指标中排除，其余指标照常下载。'))
 db.execute('update index_campaigns set planned=1 where id=?',(campaign['id'],))

def records(kind,code,rows,lo,hi,currency='CNY'):
 result=[]
 if kind in LIVE:
  if kind=='index-hot' and any(r.get('stockCode')!=code for r in rows):raise api.BatchIssue('收益率代码不匹配。')
  for r in rows:
   if not isinstance(r,dict) or not MEMBER_CODE.fullmatch(str(r.get('stockCode',''))):raise api.BatchIssue('跟踪基金或收益率返回无效代码。')
  body=dict(indexCode=code,snapshotDate=str(api.today()),sourceMode='current',
            funds=rows) if kind=='index-tracking-fund' else dict(indexCode=code,snapshotDate=str(api.today()),sourceMode='current',returns=rows)
  return [dict(day=str(api.today()),body=json.dumps(body,ensure_ascii=False,allow_nan=False,separators=(',',':')))],0
 for r in rows:
  if not isinstance(r,dict):raise api.BatchIssue('指数返回数据行无效。')
  if kind=='index-constituents':
   if r.get('stockCode')!=code or not isinstance(r.get('constituents'),list):raise api.BatchIssue('指数样本响应不匹配。')
   missing=sum(x.get('stockCode') in (None,'') for x in r['constituents'] if isinstance(x,dict))
   if any(not isinstance(x,dict) or (x.get('stockCode') not in (None,'') and (not isinstance(x.get('stockCode'),str) or not MEMBER_CODE.fullmatch(x['stockCode']))) for x in r['constituents']):
    raise api.BatchIssue('样本代码异常。')
   day=hi
   body=dict(r,indexCode=code,requestedDate=hi)
   if missing:body['sourceCodeMissing']=missing
  else:
   if kind!='index-weightings' and r.get('stockCode',code)!=code:raise api.BatchIssue('指数代码不匹配。')
   # Financial statements can be in CNY while the corresponding index is in HKD.
   # Preserve the response currency and label the index denomination separately.
   if kind in FS and r.get('currency') not in ('CNY','HKD','USD'):raise api.BatchIssue('指数财报缺少可识别币种。')
   if 'currency' in r and r['currency'] not in ('CNY','HKD','USD'):raise api.BatchIssue('指数币种不可识别。')
   day=api.data_day(r.get('date'))
   if not lo<=day<=hi:raise api.BatchIssue('指数返回日期超出请求范围 '+day+'。')
   body=dict(r,indexCode=code,indexCurrency=currency)
   if kind=='index-weightings':
    w=r.get('weighting')
    member=r.get('stockCode')
    if (member not in (None,'') and (not isinstance(member,str) or not MEMBER_CODE.fullmatch(member))) or isinstance(w,bool) or not isinstance(w,(int,float)) or not math.isfinite(w) or not 0<=w<=1:
     raise api.BatchIssue('指数权重或样本代码异常。')
    if member in (None,''):body['sourceCodeMissing']=1
  result.append(dict(day=day,body=json.dumps(body,ensure_ascii=False,allow_nan=False,separators=(',',':'))))
 return result,0
