"""Persistent paper portfolios. Owned by the supervised local web service."""
from pathlib import Path
from datetime import timedelta,date
from concurrent.futures import ThreadPoolExecutor,as_completed
from contextlib import closing
import csv,io,json,threading,time,sqlite3
from paper_store import DB,HOME,db,schema,get,put,event,now,encode
from paper_feed import Feed
from paper_engine import rebuild,performance
from paper_metrics import metrics
import opportunities

class Paper:
    def __init__(self,path=DB,feed=None,screen=None):
        self.path=Path(path);self.feed=feed or Feed();self.screen=screen or opportunities.snapshot
        self.thread=None;self.lock=threading.Lock();self.stop=threading.Event()
        self.checked=0.;self.retry=0.;self.note='等待定时更新';self.initialized=False
    def ensure(self):
        if self.initialized:return
        if not self.path.parent.parent.exists():raise OSError('D盘数据目录未就绪')
        schema(self.path)
        self.initialized=True
    def seed(self):
        self.ensure()
        with db(self.path) as c:
            if get(c,'created'):return
        x=self.screen()
        if x['stocks'].get('error') or x['indices'].get('error'):raise ValueError('候选数据暂不可用')
        created=now().isoformat(timespec='seconds')
        stk=x['stocks']['rows'];ix=[r for r in x['indices']['rows'] if r['score']<=20 and any((f[2] or 0)>=1 for f in r['etfs'])]
        if not stk or not ix:raise ValueError('初始候选缺失')
        rows=[
          ('stocks','个股候选等权','stock',[(r['code'],r['name'],'sh' if r['code'].startswith('6') else 'bj' if r['code'].startswith(('4','8','9')) else 'sz','stock',dict(r,signalDay=x['stocks']['day'])) for r in stk]),
          ('etfs','指数 ETF 候选等权','etf',[(r['etfs'][0][0],r['etfs'][0][1],'sh' if r['etfs'][0][0].startswith('5') else 'sz','etf',dict(index=r['code'],indexName=r['name'],score=r['score'],size=r['etfs'][0][2],signalDay=x['indices']['day'],fundDay=r['asof'])) for r in ix]),
          ('csi300','沪深300 ETF 对照','benchmark',[('510300','沪深300ETF华泰柏瑞','sh','etf',{'benchmark':True})]),
          ('dividend','中证红利 ETF 对照','benchmark',[('515180','红利ETF易方达','sh','etf',{'benchmark':True})])]
        with db(self.path) as c:
            c.execute('begin immediate')
            if get(c,'created'):return
            for ident,name,kind,picks in rows:
                if len({p[0] for p in picks})!=len(picks):raise ValueError('duplicate initial securities')
                c.execute('insert into cohorts values(?,?,?,?,?,?)',(ident,name,kind,created,1_000_000,'冻结建仓名单，等额预算，单次买入并持有'))
                for code,title,ex,typ,reason in picks:
                    c.execute('insert into picks values(?,?,?,?,?,?,?)',(ident,code,title,ex,typ,1/len(picks),encode(reason)))
            put(c,'created',created);put(c,'rules',dict(capital=1000000,commission=.00025,minimum=5,slippage=.00025,lot=100,cashRate=0,waitSessions=5,reviewDays=126,drawdownWatch=.2))
            put(c,'lastSignal',dict(stock=x['stocks']['day'],index=x['indices']['day'],etf=x['indices'].get('fundDay')))
            c.execute('insert into observations values(?,?)',(created[:10],encode(x)))
            event(c,'info',f'建立前瞻模拟。个股 {len(stk)} 只，指数 ETF {len(ix)} 只，2 个独立基准。决定时间 {created}')
    def tick(self,force=False):
        t=time.monotonic()
        if not force and t-self.checked<30:return
        self.checked=t
        if self.stop.is_set() or (self.thread and self.thread.is_alive()) or t<self.retry:return
        n=now();target=n.date() if (n.hour,n.minute)>=(16,15) else n.date()-timedelta(days=1)
        try:
            self.ensure()
            with db(self.path) as c:last=get(c,'probeDate')
            if last==str(target) and not force:return
        except (OSError,sqlite3.Error):self.note='D盘数据未就绪';self.retry=t+120;return
        self.thread=threading.Thread(target=self.run,daemon=True,name='paper-portfolio')
        self.thread.start()
    def run(self):
        if not self.lock.acquire(blocking=False):return
        try:
            self.seed()
            n=now();end=str(n.date() if (n.hour,n.minute)>=(16,15) else n.date()-timedelta(days=1))
            self.note='核对 A 股交易日'
            sessions=self.feed.calendar(end)
            if not sessions:raise ValueError('交易日线为空')
            with db(self.path) as c:
                created=get(c,'created')
                last=get(c,'lastDay')
                for dt in sessions:c.execute('insert or ignore into sessions values(?)',(dt,))
                cohorts=c.execute('select * from cohorts order by id').fetchall()
                securities={r['code']:dict(r) for r in c.execute('select * from picks')}
                first=c.execute('select min(day) from sessions where day>?',(created[:10],)).fetchone()[0]
                latest=max(sessions)
                start=(date.fromisoformat(last or created[:10])-timedelta(days=12)).isoformat()
                pending_errors=get(c,'errors',[])
                if last==latest and pending_errors:
                    retry_codes={e.split(' ',1)[0] for e in pending_errors}
                    securities={code:p for code,p in securities.items() if code in retry_codes}
                fetch_needed=first is not None and (not last or latest>last or bool(pending_errors))
            errors=[]
            if fetch_needed:
                self.note=f'更新 {len(securities)} 个标的的公开日线'
                def task(item):
                    code,p=item
                    if self.stop.is_set():raise InterruptedError()
                    return code,self.feed.bars(code,p['exchange'],p['kind'],start,latest)
                with ThreadPoolExecutor(2) as pool:
                    jobs={pool.submit(task,item):item[0] for item in securities.items()}
                    for ix,job in enumerate(as_completed(jobs)):
                        if self.stop.is_set():return
                        code=jobs[job]
                        try:
                            code,rows=job.result()
                            rows=sorted(rows,key=lambda r:r['day'])
                            values=[]
                            for prev,row in zip(rows,rows[1:]):
                                ret=row['aclose']/prev['aclose']-1
                                if not -.55<ret<1.5:raise ValueError('复权日收益异常')
                                # Missing security bars may represent suspension or a data gap.
                                gap=any(prev['day']<dt<row['day'] for dt in sessions)
                                values.append((code,row['day'],encode(dict(row,previous=prev['day'],**{'return':ret},gap=gap)),n.isoformat(timespec='seconds')))
                            with db(self.path) as c:c.executemany('insert or replace into bars values(?,?,?,?)',values)
                        except (OSError,ValueError,KeyError,TypeError,IndexError) as e:
                            errors.append(code+' '+str(e)[:65])
                        self.note=f'行情处理 {ix+1}/{len(securities)}'
                with db(self.path) as c:
                    c.execute('begin immediate')
                    allcurves=[rebuild(c,cohort) for cohort in cohorts]
                    incomplete=any(curve and curve[-1]['issues'] for curve in allcurves)
                    for curve in allcurves:
                        if curve:
                            for pos in curve[-1]['positions']:
                                if pos['state']=='holding' and pos['last']!=latest:
                                    message=pos['code']+' 最新日线待补'
                                    if not any(e.startswith(pos['code']+' ') for e in errors):errors.append(message)
                    put(c,'lastDay',latest);put(c,'incomplete',bool(errors or incomplete))
                    put(c,'errors',errors[:100])
                    event(c,'warning' if errors or incomplete else 'info',f'更新到 {latest}，行情失败 {len(errors)} 项，'+('有缺口待重试' if errors or incomplete else '已对账'))
                    if errors:self.retry=time.monotonic()+120
            # New selections are logged separately. They never replace the original picks.
            with db(self.path) as c:observed=c.execute('select 1 from observations where day=?',(end,)).fetchone()
            if not observed and not self.stop.is_set():
                x=self.screen()
                if not x['stocks'].get('error') and not x['indices'].get('error'):
                    with db(self.path) as c:c.execute('insert or ignore into observations values(?,?)',(end,encode(x)))
            with db(self.path) as c:
                put(c,'lastCheck',now().isoformat(timespec='seconds'))
                put(c,'calendarDay',latest)
                put(c,'probeDate',end if not get(c,'errors') else None)
                if not first:event(c,'info','建仓决定晚于本日收盘，等待下一个有效交易日。')
            self.backup()
            self.note=('已更新 '+latest) if first else '等待决定日期之后的首个有效 A 股交易日'
        except (OSError,sqlite3.Error,ValueError,KeyError,TypeError) as e:
            self.retry=time.monotonic()+120;self.note='更新未完成，2 分钟后重试 · '+str(e)[:100]
            try:
                with db(self.path) as c:event(c,'warning',self.note)
            except (OSError,sqlite3.Error):pass
        finally:self.lock.release()
    def backup(self):
        # A transactionally consistent local recovery snapshot. Keep last ten checks.
        target=self.path.parent/'Recovery'
        target.mkdir(exist_ok=True)
        name=now().strftime('%Y%m%d-%H%M%S')+'.sqlite3'
        temp=target/(name+'.part')
        with db(self.path) as source,closing(sqlite3.connect(temp)) as dest:source.backup(dest)
        temp.replace(target/name)
        for p in sorted(target.glob('*.sqlite3'))[:-10]:p.unlink()
    def status(self):
        self.ensure()
        with db(self.path) as c:
            created=get(c,'created')
            groups=[]
            for cohort in c.execute('select * from cohorts order by case id when "stocks" then 0 when "etfs" then 1 else 2 end,id').fetchall():
                curve=[json.loads(r[0]) for r in c.execute('select body from nav where cohort=? order by day',(cohort['id'],))]
                picks=[{**dict(p),'reason':json.loads(p['reason'])} for p in c.execute('select * from picks where cohort=? order by code',(cohort['id'],))]
                met=performance(curve,cohort['capital'])
                if curve:
                    for pos in met['last']['positions']:
                        slot=pos['budget']
                        values=[]
                        for frame in curve:
                            t=next(v for v in frame['positions'] if v['code']==pos['code'])
                            values.append(t['value']+slot-t.get('spent',0))
                        pos['metrics']=metrics(values,slot)
                groups.append(dict(cohort=cohort['id'],name=cohort['name'],kind=cohort['kind'],capital=cohort['capital'],picks=picks,metrics=met,curve=[dict(day=r['day'],total=r['total'],issues=len(r['issues'])) for r in curve]))
            refs={g['cohort']:g for g in groups}
            for g in groups:
                m=g['metrics'];m['excess']={}
                for key in ['csi300','dividend']:
                    b=refs.get(key)
                    if b and m['days'] and m['quality']=='完整' and b['metrics']['quality']=='完整' and m['days']==b['metrics']['days']:
                        m['excess'][key]=m['total']-b['metrics']['total']
                if m['days']>=126 and m['quality']=='完整' and g['kind']!='benchmark' and m['mdd']<.2:
                    m['assessment']='阶段性达标，继续观察' if m['excess'].get('csi300',-99)>=0 else '同期落后沪深300 ETF，需复盘'
            observations=[]
            for row in c.execute('select day,body from observations order by day desc limit 30'):
                x=json.loads(row['body'])
                ss=x['stocks']['rows'];inds=[r for r in x['indices']['rows'] if r['score']<=20 and any((f[2] or 0)>=1 for f in r['etfs'])]
                observations.append(dict(day=row['day'],stocks=len(ss),indices=len(inds),stockCodes=[r['code'] for r in ss],indexCodes=[r['code'] for r in inds]))
            return dict(created=created,now=now().isoformat(timespec='seconds'),note=self.note,busy=bool(self.thread and self.thread.is_alive()),rules=get(c,'rules'),signal=get(c,'lastSignal'),
                 checked=get(c,'lastCheck'),calendar=get(c,'calendarDay'),groups=groups,errors=get(c,'errors',[]),observations=observations,
                 events=[dict(r) for r in c.execute('select at,level,message from events order by id desc limit 12')])
    def export(self):
        self.ensure()
        out=io.StringIO(newline='');writer=csv.writer(out)
        writer.writerow(['组合','日期','总资产','可用现金','缺口数'])
        with db(self.path) as c:
            for r in c.execute('select cohort,day,body from nav order by day,cohort'):
                x=json.loads(r['body']);writer.writerow([r['cohort'],r['day'],x['total'],x['cash'],len(x['issues'])])
        return ('\ufeff'+out.getvalue()).encode('utf8')
    def shutdown(self):
        self.stop.set()
        if self.thread:self.thread.join(timeout=12)

paper=Paper()
