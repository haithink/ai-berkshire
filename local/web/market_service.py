"""Daily local valuations, versioned research and a single supervised campaign."""
import json,time,threading,sqlite3,statistics,traceback,logging,math
from contextlib import closing
from datetime import date,timedelta
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from market_budget import transient,RATE_LIMIT_SECONDS,DB,conn,get,put,setup,totals,identity,model,stamp,now,allowed,Block,Wait,Missing,Budget,CAP,TRIAL
import market_facts as facts
import market_refresh as feed
import market_research as analysis
from market_facts import encode
from research import Issue
LOG=logging.getLogger('market')
COLUMNS='code name exchange sector sub family price day pe pb peRank pbRank divYield yieldRank profitYears divYears basis rank margin confidence zone values roe5 profitCagr revCagr peer drawdown earnChange'.split()

def stats_for(doc,prev):
    out={k:doc.get(k) for k in COLUMNS}
    out.update(negative=doc['margins'][0] if doc['margins'] else None,risks=len(doc['risk']),missing=len(doc['missing']),
       period=doc['latest'].get('end'),version=analysis.brief_version(doc))
    old=prev.get('price')
    out['change']=facts.delta(doc['price'],old) if old else None
    out['signal']=None
    if prev and doc['margin']!=None and doc['margin']>=30 and (prev.get('margin') or 0)<30:out['signal']='进入30%观察区'
    elif prev and prev.get('version')!=out['version']:out['signal']='新披露待核'
    elif prev and (out['change'] or 0)<-3:out['signal']='价格回落，资料未变'
    return out
def peers(docs):
    groups=defaultdict(list)
    for d in docs:groups[d['sector']].append(d)
    for sector,rows in groups.items():
        for k in ('roe5','profitCagr','pe','pb'):
            ranked=sorted(r[k] for r in rows if r[k]!=None and (k not in ('pe','pb') or r[k]>0))
            if not ranked:continue
            med=round(statistics.median(ranked),2)
            import bisect
            for r in rows:
                value=r[k]
                ix=len(ranked)-bisect.bisect_right(ranked,value)+1 if value!=None and (k not in ('pe','pb') or value>0) else None
                r.setdefault('peer',{})[k]=[ix,len(ranked),med]
def next_day():
    d=now()
    if d.hour<17:d-=timedelta(days=1)
    while d.weekday()>=5:d-=timedelta(days=1)
    return str(d.date())

class Market:
    def __init__(self,center,loader,holdings,path=DB):
        self.path=path;self.center=center;self.loader=loader;self.holdings=holdings
        self.stop=threading.Event()
        self.thread=None;self.note='等待启动';self.ready=False;self.last=0;self.lock=threading.Lock()
        self.account=Budget(path,self.stop.is_set)
        self.cache=None;self.guard=None;self.startlock=threading.Lock()

    def listing(self):
        if self.cache and time.monotonic()-self.cache[0]<12:return self.cache[1]
        self.init()
        try:held={p['code'] for p in self.holdings()['positions'] if p['category']=='A 股个股'}
        except Exception:held=None
        out=[]
        with conn(self.path) as db:
            for row in db.execute("""select s.summary,b.state,b.phase,b.error,json_extract(b.report,'$.score') score,
              json_extract(b.report,'$.scores') scores,json_extract(b.report,'$.confidence') grade,
              json_array_length(b.report,'$.gaps') gaps,t.rank,t.state fullstate,b.updated
              from stocks s left join briefs b on s.code=b.code and b.version=json_extract(s.summary,'$.version')
              left join shortlist t on t.code=s.code where s.active=1 order by s.ord"""):
                r=json.loads(row['summary'])
                r.update(held=r['code'] in held if held!=None else None,state=row['state'],phase=row['phase'],error=row['error'],
                  score=row['score'],scores=json.loads(row['scores']) if row['scores'] else [],grade=row['grade'],gaps=row['gaps'],
                  track=row['rank'],deep=row['fullstate'],updated=row['updated'])
                out.append(r)
        self.cache=time.monotonic(),out
        return out
    def detail(self,code,version):
        self.init()
        with conn(self.path) as db:
            r=db.execute('select * from stocks where code=?',(code,)).fetchone()
            if not r:raise Issue('未找到该证券。')
            current=json.loads(r['summary'])['version']
            b=db.execute('select * from briefs where code=? and version=?',(code,version or current)).fetchone()
            if not b:raise Issue('该版本不存在。')
            f=db.execute('select rank,state,error,report from shortlist where code=?',(code,)).fetchone()
            return dict(code=code,doc=json.loads(r['facts']),packet=json.loads(b['packet']),report=json.loads(b['report']) if b['report'] else None,
             error=b['error'],state=b['state'],current=current,version=b['version'],history=[dict(v) for v in db.execute(
              'select version,updated,state from briefs where code=? order by updated desc',(code,))],
             full=({**dict(f),'report':json.loads(f['report']) if f['report'] else None} if f else None),
             ledger=[dict(x) for x in db.execute('select stage,phase,at,status,cost,input,output,detail from ledger where code=? order by id desc limit 60',(code,))],
             snapshots=[json.loads(x[0]) for x in db.execute('select body from snapshots where code=? order by day desc limit 60',(code,))])

    def loop(self):
        while not self.stop.is_set():
            try:
                with conn(self.path) as db:
                    active=get(db,'enabled')
                    update=get(db,'refresh')!=next_day() and time.time()>=get(db,'refreshRetry',0)
                    who=get(db,'identity')
                    sleep=get(db,'waitUntil',0)-time.time()
                    probing=bool(get(db,'probeOps',[]))
                if update and who:
                    try:self.refresh()
                    except InterruptedError:return
                    except Exception as e:
                        reason=str(e)[:120] if isinstance(e,Issue) else type(e).__name__
                        self.note='更新暂停 · '+reason
                        with conn(self.path) as db:
                            put(db,'refreshRetry',time.time()+60);put(db,'refreshError',reason)
                        LOG.exception('market data refresh failed')
                    continue
                with conn(self.path) as db:
                    if not active:self.note=get(db,'block') or '已暂停';self.stop.wait(2);continue
                    if get(db,'refresh')!=next_day():
                        self.note='等待当日名单与行情更新 · '+get(db,'refreshError','');self.stop.wait(2);continue
                    if not allowed():self.note='高峰暂停，空闲时段自动继续';self.stop.wait(4);continue
                    if sleep>0:
                        cause='平台返回 HTTP 429' if get(db,'waitCause')=='429' else '网络连接异常'
                        self.note=f'{cause}，约 {math.ceil(sleep)} 秒后用一个待续研请求重试'
                        self.stop.wait(min(3,sleep))
                        continue
                    if who!=identity(model.read()):raise Block('平台或密钥已更改，请复核后继续。')
                    passed=get(db,'passed',False)
                    rows=db.execute("""select b.* from briefs b join stocks s on s.code=b.code and s.active=1
                      and json_extract(s.summary,'$.version')=b.version where b.state='queued' and (b.phase='pilot' or ?)
                      order by b.priority limit ?""",(passed,1 if probing else (4 if passed else 3))).fetchall()
                    full=None
                    if not rows:
                        if not passed:
                            if self.graduate(db):continue
                            raise Block('试点缺少可用样本，已暂停。')
                        if not get(db,'ranked'):self.shortlist(db)
                        full=db.execute("select t.* from shortlist t join stocks s on t.code=s.code where s.active=1 and state='queued' order by rank limit 1").fetchone()
                if rows:
                    self.note=('单次续研验证连接' if probing else '全市场' if passed else '30家试点')+' · '+'、'.join(x['code'] for x in rows)
                    with ThreadPoolExecutor(len(rows)) as pool:
                        calls=[pool.submit(self.one,x,who) for x in rows]
                        for f in calls:f.result()
                elif full:
                    self.note=f"重点深研 {full['rank']}/100 · {full['code']}"
                    self.full(full)
                else:
                    # The user authorised one campaign. Keep local quotes current without reauthorising paid runs.
                    with conn(self.path) as db:
                        db.execute('begin immediate')
                        self.note='本轮研究已结束，后续仅更新本地数据。'
                        put(db,'finished',stamp());put(db,'enabled',False);put(db,'block',self.note)
                    self.stop.wait(2)
            except Block as e:self.halt(str(e))
            except Exception as e:
                LOG.exception('market task stopped')
                self.halt('任务暂停 · '+type(e).__name__)
    def control(self,b):
        self.init()
        action=b.get('action')
        with conn(self.path) as db:
            db.execute('begin immediate')
            if action=='pause':put(db,'enabled',False);put(db,'block','手动暂停，已发送的请求会完成结算')
            elif action=='refresh':put(db,'refresh','');put(db,'refreshRetry',0)
            elif action in ('start','resume'):
                raw=model.read();new=identity(raw)
                if not get(db,'identity'):
                    if action!='start':raise Issue('尚未开始研究。')
                    t=model.last_test(raw,new['tools'])
                    if not t or not t['ok']:raise Issue('请先通过已保存平台的连接测试。')
                    put(db,'identity',new)
                if new!=get(db,'identity'):raise Issue('平台或费率已变化，不能沿用旧授权。')
                if totals(db)['spent']>=CAP:raise Issue('全局额度已用尽。')
                put(db,'enabled',True);put(db,'block','');put(db,'finished',None)
            elif action=='retry':
                db.execute("""update briefs set state='queued' where state='gap' and not exists
                 (select 1 from ledger l where l.code=briefs.code and l.version=briefs.version and l.status='unknown' group by stage having count(*)>=2)""")
                db.execute("update shortlist set state='queued' where state='gap'")
            else:raise Issue('未知研究操作。')
        self.cache=None;self.tick()
        return self.status()
    def status(self):
        self.init()
        with conn(self.path) as db:
            counts=dict(db.execute("""select b.state,count(*) from stocks s join briefs b on b.code=s.code
             and b.version=json_extract(s.summary,'$.version') where s.active=1 group by b.state"""))
            group=dict(db.execute('select state,count(*) from shortlist group by state'))
            return dict(note=self.note,finished=get(db,'finished'),enabled=get(db,'enabled'),blocked=get(db,'block'),money=totals(db),cap=CAP,trialLimit=TRIAL,
                        started=get(db,'started'),rateLimitSeconds=RATE_LIMIT_SECONDS,probing=bool(get(db,'probeOps',[])),retryIn=max(0,math.ceil(get(db,'waitUntil',0)-time.time())),now=stamp(),off=allowed(),profile=get(db,'identity'),counts=counts,total=sum(counts.values()),
                        deep=group,pilot=get(db,'pilot',[]),passed=get(db,'passed',False),quality=get(db,'review'),feed=get(db,'feed',{}),
                        at=get(db,'refreshStamp'),ranked=get(db,'ranked'),refreshError=get(db,'refreshError') if get(db,'refreshRetry') else None)
    def tick(self):
        with self.startlock:self._tick()
    def _tick(self):
        if self.stop.is_set() or time.monotonic()-self.last<4:return
        self.last=time.monotonic()
        if self.thread and self.thread.is_alive():return
        if not self.ready:
            if not self.path.exists():return
            self.init()
        self.thread=threading.Thread(target=self.loop,daemon=True,name='market-research')
        self.thread.start()
    def init(self):
        with self.lock:
            if not self.ready:
                self.center.check()
                if self.guard is None:
                    # Prevent another process from recovering requests still in flight.
                    import msvcrt
                    self.path.parent.mkdir(parents=True,exist_ok=True)
                    guard=self.path.with_suffix('.lock').open('a+b')
                    guard.seek(0)
                    try:msvcrt.locking(guard.fileno(),msvcrt.LK_NBLCK,1)
                    except OSError:
                        guard.close()
                        raise Issue('全市场队列正由另一服务使用，请勿重复启动。') from None
                    self.guard=guard
                setup(self.path)
                with conn(self.path) as db:
                    if get(db,'qualityVersion',0)<3:
                        for x in db.execute("select * from briefs where phase='pilot' and state='done'").fetchall():
                            reviewed=analysis.review_numbers(json.loads(x['report']),json.loads(x['packet']))
                            db.execute('update briefs set report=? where code=? and version=?',(encode(reviewed),x['code'],x['version']))
                        put(db,'qualityVersion',3)
                self.ready=True
    def shutdown(self):
        self.stop.set()
        if self.thread:self.thread.join(timeout=8)
        if self.guard and not (self.thread and self.thread.is_alive()):
            self.guard.close();self.guard=None
    def progress(self,msg):self.note=msg
    def halt(self,reason):
        self.note=reason
        with conn(self.path) as db:
            put(db,'enabled',False);put(db,'block',reason)
    def refresh(self):
        self.note='同步沪深北上市及风险警示名单'
        items,source=feed.directory(self.center,self.stop.is_set)
        today=str(now().date())
        quotes=feed.quotes(items,self.stop.is_set,self.progress)
        flagged=[c for c,r in quotes.items() if facts.flagged(r['name'])]
        for c in flagged:items.pop(c,None)
        source.update(quoteExcluded=len(flagged),quotes=len(quotes),day=today,universe=len(items))
        updates,issues=feed.fresh_data(self.center,items,self.stop.is_set,self.progress)
        source.update(incremental=len(updates),issues=issues)
        with conn(self.path) as db:put(db,'feed',source)
        def show(ix,c,err):
            self.note=f'核对本地档案 {ix}/{len(items)} · {c} '+err
        facts.build(items,show,self.stop.is_set)
        with conn(self.path) as db:
            old={r[0]:json.loads(r[1]) for r in db.execute('select code,summary from stocks')}
        docs=[];bad=[]
        with closing(facts.cache()) as cache:
            for i,(c,meta) in enumerate(items.items()):
                if self.stop.is_set():raise InterruptedError()
                if i%100==0:self.note=f'本地指标与三情景估值 {i}/{len(items)}'
                try:
                    f=facts.cached(cache,c)
                    if not f:raise ValueError()
                    f=feed.merge(f,updates.get(c,{}))
                    doc=facts.assess(f,meta,quotes.get(c,{}),now().date())
                    h=f['hist']
                    if h and quotes.get(c) and h[0][0]==doc['day'] and abs(h[0][1]-doc['price'])>.011:
                        doc['missing'].append('两行情源收盘价不一致');doc['confidence']='低'
                    doc['asof']=today
                    docs.append(doc)
                except Exception as exc:
                    bad.append([c,type(exc).__name__])
        if len(docs)<len(items)*.96:raise Issue('本地数据异常，请检查 D 盘档案。')
        self.note='计算行业排名和增量变化'
        peers(docs)
        source['bad']=bad;source['freshFS']=sum('fs' in x for x in updates.values())
        source['quoteDay']=max((r['day'] for r in quotes.values()),default='')
        # Keep incomplete new listings visible even without local financial history.
        for c,err in bad:
            meta=items[c]
            f=dict(fs=[],hist=[],sector='未分类',sub='未分类',shareDay='',divs={},products=[],business='',risks=[],drawdown=None,
               volatility=None,days=0,pledgeDay='',pledge=None,segDay='',notices=[])
            doc=facts.assess(f,meta,quotes.get(c,{}),now().date())
            doc['asof']=today;docs.append(doc)
        with conn(self.path) as db:
            db.execute('begin immediate')
            pilot=get(db,'pilot')
            if not pilot:
                eligible=[d['code'] for d in docs if d['latest'] and d['price']]
                pilot=list(dict.fromkeys([c for c in facts.PILOT if c in eligible]+eligible))[:30]
                put(db,'pilot',pilot)
            db.execute('update stocks set active=0')
            for ix,d in enumerate(docs):
                c=d['code'];summary=stats_for(d,old.get(c,{}));ver=summary['version']
                order=pilot.index(c) if c in pilot else 100+ix
                db.execute('insert or replace into stocks values(?,1,?,?,?,?)',(c,encode(summary),encode(d),order,today))
                db.execute('insert or ignore into snapshots values(?,?,?)',(c,today,encode(summary)))
                # A completed version is reused when only the quote changes.
                phase='pilot' if c in pilot and not get(db,'passed') else 'market'
                exists=db.execute('select state from briefs where code=? and version=?',(c,ver)).fetchone()
                if not exists:
                    db.execute("insert into briefs values(?,?,?,'queued',?,?,null,'',?)",(c,ver,phase,stamp(),encode(d),order))
                elif exists[0]=='queued':
                    db.execute("""update briefs set packet=? where code=? and version=? and not exists
                      (select 1 from ledger where code=? and version=?)""",(encode(d),c,ver,c,ver))
            put(db,'feed',source);put(db,'refresh',next_day());put(db,'refreshStamp',stamp());put(db,'refreshRetry',0)
        self.cache=None
    def one(self,x,who):
        c=x['code'];v=x['version']
        with conn(self.path) as db:
            if not db.execute("update briefs set state='running',updated=? where code=? and version=? and state='queued'",(stamp(),c,v)).rowcount:return
        result=None;why='';state='queued'
        try:
            doc=json.loads(x['packet'])
            result=analysis.brief(self.account,doc,v,x['phase'],who)
            state='done'
        except Block as e:self.halt(str(e))
        except Wait:pass
        except Exception as exc:
            why=str(exc)[:170] if isinstance(exc,Issue) else type(exc).__name__
            with conn(self.path) as db:
                db.create_function('is_transient',1,transient)
                n=db.execute("select max(n) from (select count(*) n from ledger where code=? and version=? and status not in ('unsent','ok') and not (status='unknown' and is_transient(detail)) group by stage)",(c,v)).fetchone()[0] or 0
            if n!=1 or (x['error'] and not transient(x['error'])):state='gap'
        finally:
            with conn(self.path) as db:
                db.execute('update briefs set state=?,report=?,error=?,updated=? where code=? and version=?',
                           (state,encode(result) if result else None,why,stamp(),c,v))
            self.cache=None
    def graduate(self,db):
        rows=db.execute("""select b.* from briefs b join stocks s on s.code=b.code and s.active=1
          and json_extract(s.summary,'$.version')=b.version where b.phase='pilot'""").fetchall()
        if not rows or any(x['state'] in ('queued','running') for x in rows):return False
        docs=[json.loads(x['report']) for x in rows if x['state']=='done']
        n=len(docs)
        report=dict(count=len(rows),done=n,web=sum(bool(x['web']) for x in docs),spent=totals(db)['trial'],at=stamp(),
                    clean=sum(not any('文本数值' in g or '个别判断' in g for g in x['gaps']) for x in docs))
        report['pass']=len(rows)==30 and n>=27 and report['web']>=21 and report['clean']>=21 and report['spent']<=TRIAL
        put(db,'review',report)
        if not report['pass']:
            put(db,'enabled',False)
            put(db,'block','试点未通过质量门槛，已保留结果和断点。')
            return True
        put(db,'passed',True)
        return True
    def shortlist(self,db):
        rows=db.execute("""select s.code,s.summary,b.report from stocks s join briefs b on s.code=b.code
          and b.version=json_extract(s.summary,'$.version') where s.active=1 and b.state='done'""")
        candidates=[]
        for c,s,r in rows:
            s=json.loads(s);r=json.loads(r)
            if s['margin']==None or not r['web'] or any('文本数值' in x or '个别判断' in x or '金融企业的现金流' in x for x in r['gaps']):continue
            rank=r['score']*.65+max(-20,min(40,s['margin']))*.45+min(10,s['profitYears'])-min(15,3*s['risks'])
            candidates.append((round(rank,2),c))
        for i,(_,c) in enumerate(sorted(candidates,reverse=True)[:100]):
            db.execute("insert or ignore into shortlist values(?,?,'queued',null,null,'',?)",(c,i+1,stamp()))
        put(db,'ranked',stamp())
    def full(self,row):
        c=row['code']
        with conn(self.path) as db:
            db.execute("update shortlist set state='running' where code=?",(c,))
            d=json.loads(db.execute('select facts from stocks where code=?',(c,)).fetchone()[0])
        try:analysis.run_full(self.account,d,row,self.loader)
        except Exception as e:
            why=str(e)[:160] if isinstance(e,Issue) else type(e).__name__
            with conn(self.path) as db:paused=not get(db,'enabled') or bool(get(db,'probeOps',[]))
            state='queued' if paused or not allowed() or isinstance(e,Wait) or not row['error'] else 'gap'
            with conn(self.path) as db:db.execute("update shortlist set state=?,error=?,updated=? where code=?",(state,why,stamp(),c))
            if isinstance(e,Block):raise
        self.cache=None
