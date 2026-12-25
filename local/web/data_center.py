"""Local A-share data centre. Plans do not start network work without explicit confirmation."""
import ctypes
import hashlib
import json
import os
import re
import shutil
import sqlite3
import sys
import threading
import time
import uuid
from collections import Counter,deque
from concurrent.futures import ThreadPoolExecutor,wait,FIRST_COMPLETED
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path
from research import Issue
import lxr_api as api
import lxr_rate as rate
import lxr_expand as expand
import lxr_filings as archive
import lxr_recovery as recovery
import lxr_index as indices

HOME=Path('D:/InvestmentData')
BACKUP=Path('F:/InvestmentDataBackup')
def local_volume_ids():
    config=Path(os.environ['LOCALAPPDATA'])/'AI-Berkshire/volumes.local.json'
    try:
        doc=json.loads(config.read_text('utf8'))
        return str(doc.get('data','')).lower(),str(doc.get('backup','')).lower()
    except (OSError,ValueError,TypeError):
        return '', ''
DV,FV=local_volume_ids()
sys.path.append(str(Path(__file__).with_name('data_vendor')))
SCHEMA=rate.SCHEMA+expand.SCHEMA+archive.SCHEMA+recovery.SCHEMA+indices.SCHEMA+"""
create table if not exists calls(id integer primary key,ts real,kind text);
create index if not exists call_time on calls(ts);

create table if not exists companies(code text primary key, name text, form text, body text, stamp text);
create table if not exists inventory(kind text,code text,lo text,hi text,n integer,bytes integer,stamp text,primary key(kind,code));
create table if not exists jobs(id integer primary key,kind text,created text,state text,mode text,lo text,hi text,
 total integer,completed integer default 0,n integer default 0,empty integer default 0,msg text default '',skipped integer default 0);
create table if not exists parts(job integer, seq integer,code text,lo text,hi text,state text default 'todo',primary key(job,seq));
create index if not exists pending on parts(job,state,seq);
create index if not exists parts_codes on parts(job,code);
create table if not exists directory_stage(job integer,code text,name text,form text,body text,primary key(job,code));
create table if not exists backups(stamp text,folder text,bytes integer);
create table if not exists auto_queue(id integer primary key,ids text not null);
create table if not exists batch_gaps(job integer,seq integer,msg text,primary key(job,seq));
create table if not exists overlaps(job integer,seq integer,n integer,primary key(job,seq));
pragma user_version=2;
"""

def mounted(path,expected):
    buf=ctypes.create_unicode_buffer(128)
    return bool(ctypes.windll.kernel32.GetVolumeNameForVolumeMountPointW(path.anchor,buf,len(buf))
                and bool(expected) and expected in buf.value.lower() and not path.is_junction() and not path.is_symlink())

def digest(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()

def safe_path(folder):
    if folder.is_junction() or folder.is_symlink():raise Issue('数据目录不能为重定向链接。')
    folder.mkdir(exist_ok=True)
    return folder

def windows(lo,hi):
    while lo<=hi:
        stop=min(lo+timedelta(days=365*5-1),hi)
        yield str(lo),str(stop)
        lo=stop+timedelta(days=1)

class Center:
    def __init__(self,root=HOME,backup=BACKUP,client=api.Client):
        self.root,self.target,self.client=root,backup,client
        self.lock=threading.RLock()
        self.disk=threading.RLock()
        self.stop=threading.Event()
        self.active=None
        self.info=''
        self.initialized=False
        self.engine=None
        self.dir=root/'Lixinger'
        self.meta=self.dir/'index.sqlite3'
        self.parquet=self.dir/'Parquet'
        self.pace=rate.Pace()
        self.gate=threading.Lock()
        self.clients=threading.local()
        self.worker=None
        self.shutting_down=False
        self.auto=False
        self.chain=[]
        self.timing_lock=threading.Lock()
        self.timings=deque(maxlen=3000)
        from repository_backup import BackupManager
        self.backup_sync=BackupManager(self)

    def check(self):
        if self.root==HOME and not mounted(HOME,DV):raise Issue('主数据盘 D 未挂载或已变更，未写入其他磁盘。')
        if not self.root.is_dir():raise Issue('主数据目录不可用。')

    def paired(self):
        try:
            if self.target==BACKUP and not mounted(BACKUP,FV):return False
            tag=(self.root/'.backup-target').read_text('ascii')
            return len(tag)==36 and (self.target/'.backup-target').read_text('ascii')==tag
        except (OSError,UnicodeError):return False

    @contextmanager
    def db(self):
        self.check()
        with self.lock:
            if not self.initialized:
                safe_path(self.dir)
                safe_path(self.parquet)
            conn=sqlite3.connect(self.meta,timeout=10)
            conn.row_factory=sqlite3.Row
            try:
                with conn:
                    if not self.initialized:
                        conn.executescript(SCHEMA)
                        conn.execute("update jobs set state='paused', msg='服务重启，已保留断点。' where state='running'")
                        conn.commit()
                        self.initialized=True
                    yield conn
                    # In rollback journal mode, a long reader can block COMMIT.
                    # Retry only the open transaction, never replay file writes or counters.
                    if conn.in_transaction:
                        for attempt in range(4):
                            try:
                                conn.commit()
                                break
                            except sqlite3.OperationalError as exc:
                                if (getattr(exc,'sqlite_errorcode',None)!=sqlite3.SQLITE_BUSY
                                        or not conn.in_transaction or attempt==3):raise
                                time.sleep(0.25*(attempt+1))
            finally:conn.close()

    def sql(self):
        if self.engine is None:
            import duckdb
            self.engine=duckdb.connect(':memory:',config={'threads':2,'memory_limit':'512MB',
               'autoinstall_known_extensions':'false','autoload_known_extensions':'false'})
            self.engine.execute("set temp_directory=?", [str(self.dir/'Temp')])
        return self.engine

    def file(self,kind,code):
        if kind not in expand.ALL or not (indices.CODE if kind in indices.NAMES else api.CODE).fullmatch(code):
            raise Issue('数据类型或代码无效。')
        if kind in indices.NAMES:
            folder=safe_path(safe_path(self.parquet/'index')/kind.removeprefix('index-'))
            return folder/(code+'.parquet')
        return safe_path(self.parquet/kind)/(code+'.parquet')

    def store(self,kind,code,items):
        # Single-writer atomic replacement. Replaying an interrupted batch is idempotent.
        path=self.file(kind,code)
        out=path.with_suffix('.pending')
        engine=self.sql()
        fragment="select day,body,ordinality as pos from unnest(?::struct(day varchar,body varchar)[]) with ordinality as t(x,ordinality), lateral (select x.day as day,x.body as body)"
        engine.execute('create or replace temp table incoming as '+fragment,[items])
        if out.exists():out.unlink()
        source='select day,body,pos from incoming'
        if path.is_file():
            source+=' union all select day,body,pos from read_parquet(?) where day not in (select day from incoming)'
        # Paths are fixed internally. Only rows (never SQL) come from the upstream service.
        output=str(out).replace("'","''")
        engine.execute(f"copy ({source} order by day,pos) to '{output}' (format parquet,compression zstd)",
                       [str(path)] if path.is_file() else [])
        count=engine.execute('select count(*) from read_parquet(?)',[str(out)]).fetchone()[0]
        if count<len(items):raise Issue('落盘行数校验失败。')
        self.backup_sync.before_write(path)
        os.replace(out,path)
        return count,path.stat().st_size

    def status(self):
        with self.db() as db:
            inventory=[dict(x) for x in db.execute("""select kind,sum(n) n,count(distinct case when n>0 then code end) stocks,
              sum(bytes) bytes,min(lo) lo,max(hi) hi,max(stamp) stamp from inventory group by kind""")]
            files=dict(db.execute("""select 'archive-pdf' kind,count(*) n,count(distinct code) stocks,sum(bytes) bytes,
                min(day) lo,max(day) hi from pdf_queue where bytes>0""").fetchone())
            if files['n']:inventory.append(files)
            count=db.execute('select count(*) from companies').fetchone()[0]
            listedCount=db.execute("select count(*) from companies where json_extract(body,'$.ipoDate') is not null and substr(json_extract(body,'$.ipoDate'),1,10)<=?",(str(api.today()),)).fetchone()[0]
            last=db.execute('select * from backups order by rowid desc limit 1').fetchone()
            jobs=[dict(j) for j in db.execute("""select * from jobs order by (state='running') desc,
                (state in ('paused','queued','failed')) desc,id desc limit 256""")]
            for j in jobs:
                j['gaps']=db.execute("""select count(*) from batch_gaps g join parts p using(job,seq)
                                       where g.job=? and p.state='todo'""",(j['id'],)).fetchone()[0]
                j.update(recovery.summary(db,j['id']))
                j['duplicates']=db.execute('select coalesce(sum(n),0) from overlaps where job=?',(j['id'],)).fetchone()[0]
                if j['kind']=='index-list':j['scope']='全部大陆指数名单'
                elif j['kind']=='company':j['scope']='在市 A 股名单'
                elif j['kind']=='retired-list':j['scope']='退市 A 股名单'
                elif j['mode']=='expansion' and not j['total']:j['scope']='等待名单'
                else:
                    codes=[r[0] for r in db.execute('select distinct code from parts where job=? order by code limit 4',(j['id'],))]
                    j['scope']='、'.join(codes[:3])+(' 等多只股票' if len(codes)>3 else '')
            recent=db.execute('select count(*) from calls where ts>?',(time.time()-60,)).fetchone()[0]
            phase=db.execute("select count(*),sum(state='done'),sum(state='failed') from jobs where mode='expansion'").fetchone()
            return dict(auto=self.auto,pacing=self.pace.status(db),chain=list(self.chain),perMinute=recent,home=str(self.root),backup=str(self.target),paired=self.paired(),token=api.TOKEN.is_file(),
                extras={**expand.NAMES,**indices.NAMES},indexKinds=indices.NAMES,
                indexCount=db.execute('select count(*) from index_directory').fetchone()[0],
                indexPlanned=bool(db.execute('select 1 from index_campaigns').fetchone()),
                expansion=dict(total=phase[0],done=phase[1],failed=phase[2],blocked=expand.blocked(db)),
                kinds=api.DATASETS,snapshots=list(api.SNAPSHOTS),inventory=inventory,companies=count,listedCount=listedCount,
                free=shutil.disk_usage(self.root).free,used=sum(i['bytes'] for i in inventory)+self.meta.stat().st_size,
                today=str(api.today()),jobs=jobs,active=self.active,activity=self.info,
                directoryStamp=db.execute('select max(stamp) from companies').fetchone()[0],
                lastBackup=dict(last) if last else None,backupSync=self.backup_sync.status(),performance=self.performance(),metrics={k:len(v) for k,v in api.METRICS.items()})

    def timing(self, stage, seconds):
        with self.timing_lock:self.timings.append((time.monotonic(),stage,seconds))

    def performance(self):
        now=time.monotonic()
        with self.timing_lock:rows=[r for r in self.timings if now-r[0]<=120]
        result={}
        for stage in ('response','commit'):
            values=sorted(r[2] for r in rows if r[1]==stage)
            if values:result[stage]=dict(samples=len(values),mean=round(sum(values)/len(values),3),p95=round(values[min(len(values)-1,int(len(values)*.95))],3))
        return result

    def plan(self,b):
        kind=b.get('kind')
        if isinstance(kind,str) and kind in indices.NAMES:
            with self.db() as db:return indices.plan_kind(self,db,b)
        if not isinstance(kind,str) or kind not in api.DATASETS:raise Issue('请选择有效接口。')
        mode=b.get('mode','range')
        if mode not in ('range','update'):raise Issue('请选择下载方式。')
        lo,hi=api.iso(b.get('lo')),api.iso(b.get('hi'))
        if not api.iso('1990-01-01')<=lo<=hi<=api.today():raise Issue('日期区间需在 1990 年至今天之间。')
        if kind in api.SNAPSHOTS or kind=='company':lo=hi=api.today()
        units=[]
        skipped=0
        with self.db() as db:
            if db.execute("select count(*) from jobs where state not in ('done','cancelled')").fetchone()[0]>=75:
                raise Issue('请先完成或取消已有任务。')
            if kind=='company':units=[('',str(lo),str(hi))]
            else:
                listed=db.execute("select code,form,json_extract(body,'$.ipoDate') ipo from companies").fetchall()
                universe={r['code']:r['form'] for r in listed}
                ipos={r['code']:api.data_day(r['ipo']) for r in listed if r['ipo']}
                if b.get('all') is True:
                    codes=sorted(code for code in universe if ipos.get(code,'9999-12-31')<=str(api.today()))
                    if not codes:raise Issue('请先下载「基础信息」以取得 A 股名单。')
                else:
                    codes=sorted(set(re.findall(r'[^,，、\s]+',str(b.get('codes','')))))
                    if not codes or not all(api.CODE.fullmatch(c) for c in codes):raise Issue('请输入 6 位 A 股代码，多只用逗号分隔。')
                history={x['code']:x for x in db.execute('select * from inventory where kind=?',(kind,))}
                for code in codes:
                    if kind in api.FINANCE and code in universe and universe[code]!='non_financial':
                        skipped+=1
                        continue
                    start=lo
                    if mode=='update' and code in history and kind not in api.SNAPSHOTS:
                        row=history[code]
                        if row['n'] and not self.file(kind,code).exists():raise Issue('历史文件缺失，请先按区间重新下载。')
                        overlap=10 if kind in ('candlestick','fundamental','volatility','mutual-market','margin-trading-and-securities-lending') else 400
                        start=max(lo,api.iso(row['hi'])-timedelta(days=overlap))
                    if b.get('history') is True and mode=='range' and kind not in api.SNAPSHOTS:
                        # Stage the most recent data first. Preserve pre-IPO filings where available.
                        if code in ipos:
                            pad=0 if kind in ('candlestick','fundamental','volatility','margin-trading-and-securities-lending','mutual-market') else 5*366
                            start=max(start,api.iso(ipos[code])-timedelta(days=pad))
                        z=hi
                        span=5 if kind in ('fund-shareholders','shareholders-interaction','fund-collection-shareholders') else 9
                        while z>=start:
                            a=max(start,z-timedelta(days=span*365-1))
                            units.append((code,str(a),str(z)))
                            z=a-timedelta(days=1)
                    else:units.extend((code,a,z) for a,z in windows(start,hi))
                if b.get('history') is True:units.sort(key=lambda part:part[2],reverse=True)
            if not units:raise Issue('无适用标的或时段。金融股不使用非金融报表和估值接口。')
            job=db.execute("""insert into jobs(kind,created,state,mode,lo,hi,total,skipped)
               values(?,?,'queued',?,?,?,?,?)""",(kind,api.now(),mode,str(lo),str(hi),len(units),skipped)).lastrowid
            db.executemany('insert into parts(job,seq,code,lo,hi) values(?,?,?,?,?)',
                           ((job,n,*v) for n,v in enumerate(units)))
        return dict(id=job,total=len(units),skipped=skipped)

    def query(self,q):
        kind=q.get('kind','company')
        code=q.get('code','').strip()
        if kind not in expand.ALL:raise Issue('未知数据类型。')
        for k in ('lo','hi'):
            if q.get(k):api.iso(q[k])
        lo=q.get('lo') or '1990-01-01'
        hi=q.get('hi') or str(api.today())
        if hi<lo:raise Issue('起始日期不能晚于结束日期。')
        if not re.fullmatch('[0-9]{1,7}',q.get('offset','0')):raise Issue('页码错误。')
        offset=int(q.get('offset','0'))
        with self.disk:
            with self.db() as db:
                if kind=='retired-list':
                    hits=db.execute("""select code,retired,body from expansion_stocks where retired!=''
                        and (instr(code,?) or instr(json_extract(body,'$.name'),?)) order by code limit 31 offset ?""",
                        (code,code,offset)).fetchall()
                    return dict(rows=[dict(day=r['retired'],code=r['code'],data=json.loads(r['body'])) for r in hits[:30]],more=len(hits)>30)
                if kind=='index-list':
                    hits=db.execute("""select code,stamp,body from index_directory where instr(name,?) or instr(code,?)
                                       order by code limit 31 offset ?""",(code,code,offset)).fetchall()
                    return dict(rows=[dict(day=r['stamp'][:10],code=r['code'],data=json.loads(r['body'])) for r in hits[:30]],
                                more=len(hits)>30)
                if kind=='company':
                    hits=db.execute("""select code,stamp,body from companies where instr(name,?) or instr(code,?)
                                      order by code limit 31 offset ?""",(code,code,offset)).fetchall()
                    return dict(rows=[dict(day=r['stamp'][:10],code=r['code'],data=json.loads(r['body'])) for r in hits[:30]],more=len(hits)>30)
                if not (indices.CODE if kind in indices.NAMES else api.CODE).fullmatch(code):raise Issue('查询该接口请提供有效证券或指数代码。')
                if kind==archive.KIND:return archive.query(self,db,code,lo,hi,offset)
                inv=db.execute('select * from inventory where kind=? and code=?',(kind,code)).fetchone()
                if not inv or not inv['n']:return dict(rows=[],more=False,stamp=inv['stamp'] if inv else '')
            path=self.file(kind,code)
            if not path.is_file():raise Issue('文件缺失，请从备份恢复或补拉对应区间。')
            hits=self.sql().execute("""select day,body from read_parquet(?) where day between ? and ?
                order by day desc,pos limit 31 offset ?""",[str(path),lo,hi,offset]).fetchall()
            return dict(rows=[dict(day=day,code=code,data=json.loads(body)) for day,body in hits[:30]],
                        more=len(hits)>30,stamp=inv['stamp'])

    def recovery_details(self,q):
        if not re.fullmatch('[0-9]{1,7}',q.get('id','')) or not re.fullmatch('[0-9]{1,7}',q.get('offset','0')):
            raise Issue('任务或页码无效。')
        with self.db() as db:
            result=recovery.details(db,int(q['id']),int(q.get('offset','0')))
            result['more']=len(result['rows'])>30
            result['rows']=result['rows'][:30]
            return result

    def action(self,b):
        op=b.get('op')
        if op=='index-plan':
            with self.lock:
                if self.active is not None:raise Issue('请等待当前下载完成。')
                with self.db() as db:return indices.plan(self,db,b)
        if op=='plan':return self.plan(b)
        job=b.get('id')
        with self.lock:
            if op=='backup':
                try:return self.backup_sync.start(manual=True)
                except (ValueError,RuntimeError) as exc:raise Issue(str(exc)) from None
            if type(job)!=int:raise Issue('请选择下载任务。')
            with self.db() as db:
                j=db.execute('select * from jobs where id=?',(job,)).fetchone()
                if not j or j['state'] in ('done','cancelled'):raise Issue('任务不存在或已结束。')
                if op=='finish':
                    if self.active is not None:raise Issue('请等待当前下载完成。')
                    if b.get('confirm') is not True:raise Issue('请确认记录缺口并完成任务。')
                    recovery.finish(db,job,b.get('reason') or '已尝试补拉，当前来源无法获取。')
                    self.info='缺口已记录，任务已完成。'
                    return {'ok':True}
                if op=='pause' and self.active==job:
                    db.execute('delete from auto_queue')
                    self.auto=False
                    self.chain.clear()
                    self.stop.set()
                    self.info='正在保存已发出请求的结果，随后暂停'
                    return {'ok':True}
                if self.active==job or job in self.chain:raise Issue('请先暂停当前队列。')
                if op=='cancel':
                    db.execute("update jobs set state='cancelled',msg='保留已下载数据' where id=?",(job,))
                    db.execute('delete from directory_stage where job=?',(job,))
                    return {'ok':True}
                if op!='start' or b.get('confirm') is not True:raise Issue('需要确认访问理杏仁。')
                expand.allow(db,job)
                if self.active is not None:raise Issue('已有下载或备份正在运行。')
                if self.client is api.Client and not api.TOKEN.is_file():raise Issue('需先配置 Token。')
                if j['kind'] in api.SNAPSHOTS|{'company'} and j['hi']!=str(api.today()):
                    raise Issue('每日快照任务已跨日，请取消旧任务并新建，避免标错日期。')
                chain=b.get('chain',[])
                if not isinstance(chain,list) or len(chain)>128 or any(type(x)!=int for x in chain) or len(set(chain+[job]))!=len(chain)+1:
                    raise Issue('批量下载队列无效。')
                for child in chain:
                    pending=db.execute('select kind,hi,state from jobs where id=?',(child,)).fetchone()
                    if not pending or pending['state'] not in ('queued','paused','failed'):raise Issue('队列任务状态已变更。')
                    if pending['kind'] in api.SNAPSHOTS|{'company'} and pending['hi']!=str(api.today()):raise Issue('快照日期已变更。')
                if b.get('resolveGaps') is True:
                    for jid in [job]+chain:
                        db.execute('insert or replace into recovery_jobs values(?,?)',(jid,api.now()))
                        prior=db.execute('select * from jobs where id=?',(jid,)).fetchone()
                        recovery.note(db,jid,'恢复前状态',dict(prior))
                        recovery.note(db,jid,'本次缺口处理授权',dict(policy='先尝试补拉，无法获取的批次留档后完成'))
                        recovery.prepare(db,jid)
                db.execute("update jobs set state='running',msg='' where id=?",(job,))
                auto=b.get('auto') is True
                db.execute('delete from auto_queue')
                if auto:db.execute('insert into auto_queue values(1,?)',(json.dumps([job]+chain),))
            self.auto=auto
            self.chain=chain.copy()
            self.active=job
            self.info='准备下载'
            self.stop.clear()
            self.pace.failures=0
            self.worker=threading.Thread(target=self.run,args=(job,j['kind']),daemon=True)
            self.worker.start()
        return {'ok':True}

    def restore_queue(self):
        # Called only by the bound server. Never start unconfirmed plans or a manually paused queue.
        if not self.meta.is_file():return
        try:
            with self.lock:
                if self.active is not None:return
                with self.db() as db:
                    row=db.execute('select ids from auto_queue where id=1').fetchone()
                    if not row:return
                    states=dict(db.execute('select id,state from jobs'))
                    ids=[i for i in json.loads(row[0]) if states.get(i) in ('paused','queued','failed')]
                    if not ids:
                        db.execute('delete from auto_queue')
                        return
                self.action(dict(op='start',id=ids[0],chain=ids[1:],confirm=True,auto=True))
        except Issue as exc:self.info=str(exc)
        except Exception:self.info='自动恢复队列失败，已保留断点。请检查数据盘和索引。'

    def shutdown(self):
        with self.lock:
            self.shutting_down=True
            self.stop.set()
            self.chain.clear()
            worker=self.worker
        if worker:worker.join()

    def reserve(self,kind,part,label):
        # Only one waiter needs to check the clock. Never hold the database during a wait.
        with self.gate:
            while not self.stop.is_set():
                with self.lock:
                    if self.stop.is_set():return None
                    if kind in api.SNAPSHOTS|{'company'} and part['hi'] and part['hi']!=str(api.today()):
                        raise Issue('快照任务已经跨日，未继续写入。请新建当日任务。')
                    with self.db() as db:delay=self.pace.reserve(db,kind)
                    if not delay:
                        self.pace.last_start=time.monotonic()
                        self.pace.busy+=1
                        self.info=label
                        return self.pace.generation
                self.stop.wait(min(delay,1))

    def fetch(self,kind,part,label):
        try:
            if kind==archive.KIND:
                self.info=label
                return archive.fetch(self,part,safe_path)
            if not hasattr(self.clients,'client'):self.clients.client=self.client()
            route=kind
            if kind in indices.NAMES:
                with self.db() as db:
                    found=db.execute('select form from index_directory where code=?',(part['code'],)).fetchone()
                route,params=indices.route(kind,part,found[0] if found else '')
            elif kind in expand.NAMES:
                with self.db() as db:
                    meta=db.execute("""select form,ipo,hi from jobs left join expansion_stocks on code=?
                                     where jobs.id=?""",(part['code'],part['job'])).fetchone()
                route,params=expand.request(kind,part,*meta)
            else:params=api.payload(kind,part['code'],part['lo'],part['hi'],part['seq'])
            retry=0
            while True:
                generation=self.reserve(kind,part,label)
                if generation is None:return
                request_started=time.monotonic()
                try:
                    reply=self.clients.client(route,params)
                except api.Transient as exc:
                    with self.db() as db:
                        self.pace.slow(db,generation,getattr(exc,'cooldown',None),
                                       '接口限流（429）' if isinstance(exc,api.Throttled) else str(exc),exc.retry_after)
                        retry+=1
                        repeated=self.pace.failures>=3
                        if self.auto and repeated:
                            # Persist the circuit break across restarts. Once the service recovers,
                            # a successful response clears failures and normal pacing takes over.
                            delay=(300,900,3600)[min(self.pace.failures-3,2)] if isinstance(exc,api.Throttled) else min(300,60*2**min(self.pace.failures-3,3))
                            db.execute('update throttle set until=max(until,?) where id=1',(time.time()+delay,))
                        terminal=not self.auto and (retry>=3 or repeated)
                        if terminal:self.stop.set()
                    if terminal:raise
                    if retry>=3 and not repeated and not isinstance(exc,api.Throttled) and kind!='company':
                        raise api.BatchIssue('该批次网络请求多次失败。') from None
                else:
                    with self.db() as db:self.pace.success(db,generation)
                    return reply
                finally:
                    self.timing('response',time.monotonic()-request_started)
                    with self.lock:self.pace.busy-=1
        except (api.BatchIssue,api.Rejected):
            raise
        except Exception:
            self.stop.set()
            raise

    def directory(self,db,job,seq,response):
        rows=response['data']
        total=response.get('total')
        if not rows or type(total)!=int or not 0<total<=50000:raise Issue('基础信息分页异常，旧名单未变更。')
        for item in rows:
            code=item.get('stockCode')
            if not isinstance(code,str) or not api.CODE.fullmatch(code) or not item.get('name') or item.get('market','a') not in ('a','b'):
                raise Issue('股票名单格式错误。')
            db.execute('insert or replace into directory_stage values(?,?,?,?,?)',
                       (job,code,item['name'],item.get('fsTableType',''),json.dumps(item,ensure_ascii=False)))
        received=db.execute('select count(*) from directory_stage where job=?',(job,)).fetchone()[0]
        pages=(total+499)//500
        if seq==0:
            db.execute('update jobs set total=? where id=?',(pages,job))
            db.executemany("insert into parts(job,seq,code,lo,hi) values(?,?,'','','')",((job,i) for i in range(1,pages)))
        if received!=min(500*(seq+1),total) or pages!=db.execute('select total from jobs where id=?',(job,)).fetchone()[0]:
            raise Issue('股票分页有缺失或变化，请重新建名单任务。')
        if received==total:
            # CN stock directory paginates A and B shares together. Validate the full set first.
            num=db.execute("""select count(*) from directory_stage where job=? and
                              coalesce(json_extract(body,'$.market'),'a')='a'""",(job,)).fetchone()[0]
            if not num:raise Issue('名单不含 A 股，未覆盖旧名单。')
            db.execute('delete from companies')
            db.execute("""insert into companies select code,name,form,body,? from directory_stage where job=?
                          and coalesce(json_extract(body,'$.market'),'a')='a'""",(api.now(),job))
            db.execute("update jobs set skipped=? where id=?",(total-num,job))
            db.execute('delete from directory_stage where job=?',(job,))

    def validated(self,kind,code,rows,lo,hi):
        if kind in indices.NAMES:
            with self.db() as db:
                r=db.execute("select json_extract(body,'$.currency') from index_directory where code=?",(code,)).fetchone()
            return indices.records(kind,code,rows,lo,hi,r[0] if r and r[0] else 'CNY')
        overflow=[]
        try:items=api.records(expand.HISTORY.get(kind,kind),code,rows,lo,hi,overflow)
        except Issue as exc:raise api.BatchIssue(str(exc)) from None
        if overflow:
            # Never drop an unknown event or rewrite an adjacent day. Match every field and
            # multiplicity against the same instrument's already persisted records.
            path=self.file(kind,code)
            days=sorted({day for day,_ in overflow})
            def key(day,row):return day,json.dumps(row,sort_keys=True,allow_nan=False)
            required=Counter(key(day,row) for day,row in overflow)
            if path.is_file():
                stored=self.sql().execute("select day,body from read_parquet(?) where day in (select unnest(?))",
                                          [str(path),days]).fetchall()
                available=Counter(key(day,json.loads(body)) for day,body in stored)
                # A dividend fetched across a year boundary may omit annual context.
                # Consume exact matches first. Never discard a conflicting field or a second event.
                for identity,n in (required & available).items():
                    required[identity]-=n
                    available[identity]-=n
                if kind=='dividend':
                    for (day,raw),n in available.items():
                        saved=json.loads(raw)
                        for field in ('annualNetProfit','annualNetProfitDividendRatio'):saved.pop(field,None)
                        if not {'date','fsEndDate','currency','dividend','dividendAmount','exDate','status'}<=saved.keys():continue
                        identity=key(day,saved)
                        required[identity]-=min(n,required[identity])
            if any(n>0 for n in required.values()):
                raise api.BatchIssue('返回区间外日期 '+days[0]+'，未能核实为已有记录。')
        return items,len(overflow)

    def commit_part(self,job,kind,part,reply):
        code,lo,hi,seq=(part[k] for k in ('code','lo','hi','seq'))
        rows=reply['data']
        if kind not in ('company','retired-list','index-list') and isinstance(reply.get('total'),int) and reply['total']>len(rows):
            raise api.BatchIssue('接口返回不完整，请缩短查询范围。')
        with self.disk:
            self.check()
            duplicates=0
            if kind not in ('company','retired-list','index-list',archive.KIND) and (rows or kind in indices.LIVE):
                rows,duplicates=self.validated(kind,code,rows,lo,hi)
                source_missing=sum(json.loads(x['body']).get('sourceCodeMissing',0) for x in rows)
                if source_missing:
                    with self.db() as audit_db:
                        recovery.note(audit_db,job,f'来源记录缺少样本代码 · {code} · {lo} 至 {hi}',dict(code=code,kind=kind,count=source_missing,
                            policy='保留理杏仁原始记录和权重，不补填证券代码'))
                if rows:count,size=self.store(kind,code,rows)
                if kind in indices.LIVE and rows:lo=hi=rows[0]['day']
            with self.db() as db:
                if duplicates:db.execute('insert or replace into overlaps values(?,?,?)',(job,seq,duplicates))
                db.execute('delete from batch_gaps where job=? and seq=?',(job,seq))
                if kind=='index-list':indices.directory(db,part,reply)
                elif kind=='company':self.directory(db,job,seq,reply)
                elif kind=='retired-list':expand.directory(db,job,seq,reply)
                elif kind==archive.KIND:
                    pdf=rows[0]
                    db.execute('update pdf_queue set bytes=?,sha=?,url=?,filename=? where job=? and seq=?',
                               (pdf['size'],pdf['sha'],pdf['url'],archive.relative(code,pdf['url']).as_posix(),job,seq))
                else:
                    prior=db.execute('select * from inventory where kind=? and code=?',(kind,code)).fetchone()
                    if not rows:
                        count,size=(prior['n'],prior['bytes']) if prior else (0,0)
                    if prior:
                        lo=min(lo,prior['lo'])
                        hi=max(hi,prior['hi'])
                    db.execute('insert or replace into inventory values(?,?,?,?,?,?,?)',(kind,code,lo,hi,count,size,api.now()))
                db.execute("update parts set state='done' where job=? and seq=?",(job,seq))
                db.execute('update jobs set completed=completed+1,n=n+?,empty=empty+? where id=?',(len(rows),int(not rows),job))
                if not db.execute("select 1 from parts where job=? and state='todo' limit 1",(job,)).fetchone():
                    db.execute("update jobs set state='done' where id=?",(job,))
                    return True
        return False

    def run(self,job,kind):
        state,msg='paused','已保留断点。'
        label=expand.ALL[kind]
        # Only this coordinator writes Parquet. Completed parts may be non-contiguous.
        pending={}
        cursor=-1
        retry_pass=False
        consecutive=0
        advance=False
        width=1 if kind in ('company','retired-list','index-list',archive.KIND) else rate.WORKERS
        with self.db() as db:
            resolve=bool(db.execute('select 1 from recovery_jobs where job=?',(job,)).fetchone())
        try:
            if kind in indices.NAMES and kind!='index-list':
                with self.db() as db:
                    prerequisite=db.execute("""select c.planned from index_jobs j join index_campaigns c
                                                on c.id=j.campaign where j.job=?""",(job,)).fetchone()
                    if prerequisite and not prerequisite[0]:raise Issue('指数名单未完整下载，保留队列等待修复。')
            if kind in expand.NAMES:
                with self.db() as db:
                    if not db.execute('select total from jobs where id=?',(job,)).fetchone()[0]:
                        advance=True
                        raise Issue('缺少适用股票名单，未执行。')
            with ThreadPoolExecutor(max_workers=width,thread_name_prefix='lxr') as pool:
                while True:
                    if not self.stop.is_set() and consecutive<8 and len(pending)<width:
                        with self.db() as db:
                            parts=db.execute("""select * from parts where job=? and state='todo'
                                and seq>? order by seq limit ?""",(job,cursor,width-len(pending))).fetchall()
                        for part in parts:
                            if self.stop.is_set():break
                            if shutil.disk_usage(self.root).free<5*1024**3:
                                raise Issue('D 盘可用空间不足 5 GB，已停止。')
                            code,lo,hi,cursor=(part[k] for k in ('code','lo','hi','seq'))
                            label=f"{expand.ALL[kind]} · {code+' '+lo+' 至 '+hi if code else '第 '+str(cursor+1)+' 页'}"
                            pending[pool.submit(self.fetch,kind,part,label)]=(part,label)
                    if not pending:
                        if self.stop.is_set():break
                        with self.db() as db:
                            left=db.execute("select count(*) from parts where job=? and state='todo'",(job,)).fetchone()[0]
                            gap=db.execute('select msg from batch_gaps where job=? order by seq limit 1',(job,)).fetchone()
                        if left and not retry_pass and consecutive<8:
                            cursor=-1
                            retry_pass=True
                            consecutive=0
                            continue
                        if left:
                            state='failed'
                            reason='连续多批异常，已暂停该接口。' if consecutive>=8 else '自动补拉后仍有缺口。'
                            msg=f'{reason}剩余 {left} 批。'+(gap[0] if gap else '')
                        else:state,msg='done',''
                        advance=True
                        break
                    finished,_=wait(pending,return_when=FIRST_COMPLETED)
                    for future in finished:
                        part,label=pending.pop(future)
                        try:
                            reply=future.result()
                            if reply is not None:
                                commit_started=time.monotonic()
                                if self.commit_part(job,kind,part,reply):state,msg='done',''
                                self.timing('commit',time.monotonic()-commit_started)
                                if consecutive<8:consecutive=0
                        except (api.BatchIssue,api.Rejected) as exc:
                            if kind=='index-list' and isinstance(exc,api.Rejected):raise
                            if isinstance(exc,api.Rejected) and not resolve:
                                if kind not in expand.NAMES and kind not in indices.NAMES:raise
                                state,msg='failed',self.failure(label,exc)
                                advance=True
                                break
                            if not self.auto or kind in ('company','index-list'):
                                self.stop.set()
                                state,msg='failed',self.failure(label,exc)
                            else:
                                consecutive+=1
                                with self.db() as db:
                                    db.execute('insert or replace into batch_gaps values(?,?,?)',
                                               (job,part['seq'],self.failure(label,exc)))
                        except Exception as exc:
                            # Keep draining successful requests, but stop issuing new ones.
                            self.stop.set()
                            if state!='failed':
                                state,msg='failed',self.failure(label,exc)
                    if state=='failed' and advance:break
        except Exception as exc:
            if not advance:self.stop.set()
            state,msg='failed',self.failure(label,exc)
        finally:
            with self.lock:
                auto=self.auto
                following=self.chain if advance and not self.stop.is_set() else []
                try:
                    with self.db() as db:
                        if resolve and advance and not self.stop.is_set():
                            msg=recovery.finish(db,job,msg or '自动补拉结束，未获取的批次已留档。')
                            state='done'
                        db.execute('update jobs set state=?,msg=? where id=?',(state,msg,job))
                        if auto and not self.shutting_down and ((advance and not self.stop.is_set()) or state=='failed'):
                            if following:db.execute('update auto_queue set ids=? where id=1',(json.dumps(following),))
                            else:db.execute('delete from auto_queue')
                finally:
                    self.active=None
                    self.info=msg
                    self.auto=False
                    self.chain=[]
                if following:
                    try:recovery.export(self.dir)
                    except (OSError,sqlite3.Error,ValueError):self.info+=' 下载处理记录导出暂未成功，索引中的记录已保留。'
                    try:self.action({'op':'start','id':following[0],'confirm':True,'chain':following[1:],'auto':auto})
                    except Issue as exc:self.info=str(exc)
                elif resolve:
                    try:recovery.export(self.dir)
                    except (OSError,sqlite3.Error,ValueError):self.info+=' 下载处理记录导出暂未成功，索引中的记录已保留。'

    @staticmethod
    def failure(label,exc):
        detail=str(exc) if isinstance(exc,Issue) else '处理失败（'+type(exc).__name__+'），请检查接口、数据或磁盘。'
        return label+' · '+detail+' 已保留断点。'

    def backup(self):
        # Downloads are locked out, while local queries remain available. Never copy credentials.
        try:
            if not self.paired():raise Issue('F 盘未配对。')
            name=api.now()[:19].replace(':','')+'-'+uuid.uuid4().hex[:6]
            folder=self.target/(name+'.partial')
            folder.mkdir()
            manifest={}
            with self.db() as db:
                files=[self.file(r['kind'],r['code']) for r in db.execute('select kind,code from inventory where n>0')]
                for code,url in db.execute('select code,url from pdf_queue where bytes>0'):
                    rel=archive.relative(code,url)
                    path=safe_path(safe_path(self.dir/'Filings')/code)/rel.name
                    if path.is_symlink():raise Issue('公告路径异常。')
                    files.append(path)
                if shutil.disk_usage(folder).free < self.meta.stat().st_size+sum(x.stat().st_size for x in files)+1048576:
                    raise Issue('F 盘空间不足。')
                dest=sqlite3.connect(folder/'index.sqlite3')
                try:
                    db.backup(dest)
                    if dest.execute('pragma integrity_check').fetchone()[0]!='ok':raise Issue('备份索引检查未通过。')
                finally:dest.close()
            manifest['index.sqlite3']=digest(folder/'index.sqlite3')
            for i,src in enumerate(files,1):
                if i%100==1:
                    if not self.paired():raise Issue('移动硬盘已断开。')
                    self.info=f'备份及校验 {i} / {len(files)}'
                rel=src.relative_to(self.dir)
                dst=folder/rel
                dst.parent.mkdir(exist_ok=True,parents=True)
                shutil.copyfile(src,dst)
                sig=digest(src)
                if digest(dst)!=sig:raise Issue('备份文件校验失败。')
                manifest[rel.as_posix()]=sig
            total=sum((folder/x).stat().st_size for x in manifest)
            (folder/'manifest.json').write_text(json.dumps(manifest,indent=2),'utf8')
            if not self.paired():raise Issue('移动硬盘已断开。')
            folder.rename(self.target/name)
            with self.db() as db:db.execute('insert into backups values(?,?,?)',(api.now(),name,total))
            self.info='备份已完成并校验'
        except Exception as e:self.info=str(e) if isinstance(e,Issue) else '备份未完成，请检查磁盘连接与空间。'
        finally:
            with self.lock:self.active=None

center=Center()
