"""Offline tests. No calls to credentials, subscriptions or production storage."""
import json,pathlib,sys,threading,time,tempfile,unittest,sqlite3,shutil
from unittest.mock import patch
work=pathlib.Path(__file__).resolve().parent
base=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(base))
import data_center as dc
from research import Issue
import lxr_api as api

class TestCenter(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(dir=work)
        self.addCleanup(temp.cleanup)
        self.root=pathlib.Path(temp.name)
        self.back=self.root/'back'
        self.back.mkdir()
        for folder in (self.root,self.back):(folder/'.backup-target').write_text('x'*36,'ascii')
        self.calls=[]
        import data_backup
        backend=patch('repository_backup.BackupManager',data_backup.BackupManager)
        backend.start();self.addCleanup(backend.stop)
        self.center=dc.Center(self.root,self.back,lambda:self.mock)
        self.net=patch.object(api,'load_token',side_effect=AssertionError('no credentials'))
        self.net.start()
        self.addCleanup(self.net.stop)
        self.addCleanup(self.cleanup)

    def cleanup(self):
        self.wait()
        self.center.backup_sync.shutdown(timeout=5)
        if self.center.engine:self.center.engine.close()

    def wait(self):
        for _ in range(1500):
            with self.center.lock:
                if self.center.active is None:return
            time.sleep(.01)
        self.fail('worker timeout')

    def mock(self,k,b):
        self.calls.append((k,b))
        if k=='company':
            return dict(total=2,data=[dict(stockCode='601390',name='测试企业',fsTableType='non_financial',ipoDate='2007-12-03'),
                                      dict(stockCode='000001',name='测试银行',fsTableType='bank',ipoDate='1991-04-03')])
        if k=='indices':return dict(data=[dict(stockCode='1000011',name='测试指数')])
        if k in api.SNAPSHOTS:return dict(data=[dict(name='模拟')])
        return dict(data=[dict(date=b['endDate']+'T00:00:00+08:00',value=len(self.calls))])

    def plan(self,k='candlestick',**kw):
        return self.center.plan(dict(dict(kind=k,lo='2024-01-01',hi='2024-11-05',codes='601390'),**kw))['id']
    def state(self,n):
        return next(j for j in self.center.status()['jobs'] if j['id']==n)
    def runjob(self,n,expected='done'):
        self.center.action(dict(op='start',id=n,confirm=True))
        self.wait()
        j=self.state(n)
        self.assertEqual(j['state'],expected,j)
        return j
    def query(self,k='candlestick',**kw):
        return self.center.query(dict(dict(kind=k,code='601390'),**kw))['rows']

    def test_plan_no_network(self):
        n=self.plan()
        self.assertEqual(self.calls,[])
        self.assertEqual(self.query(),[])
        self.assertRaises(Issue,self.center.action,dict(op='start',id=n))
        self.center.action(dict(op='cancel',id=n))
        self.assertRaises(Issue,self.center.action,dict(op='start',id=n,confirm=True))
        for invalid in [dict(codes='../a'),dict(hi='2023-02-29'),dict(all=True),dict(mode='oops'),dict(lo='2026-04-05')]:
            self.assertRaises(Issue,self.plan,**invalid)
        self.assertRaises(Issue,self.query,'../../x')
        self.assertEqual(self.calls,[])

    def test_directory_and_scope(self):
        self.runjob(self.plan('company'))
        self.assertEqual(self.center.status()['companies'],2)
        self.assertEqual(self.query('company',code='银行')[0]['code'],'000001')
        n=self.plan('fs',all=True)
        self.assertEqual(self.runjob(n)['skipped'],1)
        self.assertEqual(self.calls[-1][1]['stockCodes'],['601390'])
        self.assertEqual(self.query('fs')[0]['day'],'2024-11-05')
        self.runjob(self.plan('indices'))
        self.assertEqual(self.query('indices')[0]['data']['stockCode'],'1000011')
        self.center.client=lambda:lambda k,b:dict(total=800,data=[])
        self.runjob(self.plan('company'),'failed')
        self.assertEqual(self.center.status()['companies'],2)

    def test_directory_paging(self):
        def pages(k,b):
            lo=500*b['pageIndex']
            return dict(total=501,data=[dict(stockCode=str(600000+i),name='模拟企业') for i in range(lo,min(lo+500,501))])
        self.center.client=lambda:pages
        j=self.runjob(self.plan('company'))
        self.assertEqual((j['completed'],j['total'],j['n']),(2,2,501))
        self.assertEqual(len(self.query('company',code='',offset='500')),1)

    def test_store_merge(self):
        self.runjob(self.plan())
        self.runjob(self.plan())
        self.assertEqual(len(self.query()),1)
        self.assertEqual(self.query()[0]['data']['value'],2)
        self.runjob(self.plan(mode='update',hi='2024-11-10'))
        self.assertEqual(self.calls[-1][1]['startDate'],'2024-10-26')
        self.assertEqual(len(self.query()),2)
        self.assertEqual(len(self.query(lo='2024-11-09')),1)
        self.center.client=lambda:lambda k,b:dict(data=[])
        self.assertEqual(self.runjob(self.plan())['empty'],1)
        self.assertEqual(len(self.query()),2)

    def test_fail_resume(self):
        n=self.plan(lo='2016-01-01')
        def bad(k,b):
            if self.calls:raise api.Denied('模拟权限不足')
            return self.mock(k,b)
        self.center.client=lambda:bad
        self.assertEqual(self.runjob(n,'failed')['completed'],1)
        self.center.client=lambda:self.mock
        self.assertEqual(self.runjob(n)['completed'],2)
        self.assertEqual(len(self.calls),2)
        self.assertEqual(len(self.query()),2)

    def test_pause_restart(self):
        n=self.plan(codes='000001,601390')
        ready=threading.Event()
        go=threading.Event()
        def wait(k,b):
            ready.set();go.wait(4)
            return self.mock(k,b)
        self.center.client=lambda:wait
        self.center.action(dict(op='start',confirm=True,id=n))
        self.assertTrue(ready.wait(3))
        self.assertTrue(self.center.action(dict(op='backup'))['ok'])
        self.assertEqual(self.center.active,n)
        self.center.action(dict(op='pause',id=n))
        go.set()
        self.wait()
        self.assertEqual(self.state(n)['state'],'paused')
        self.center.backup_sync.thread.join(5)
        self.center.engine.close()
        with self.center.db() as c:c.execute("update jobs set state='running'")
        self.center=dc.Center(self.root,self.back,lambda:self.mock)
        self.assertEqual(self.state(n)['state'],'paused')
        self.runjob(n)
        self.assertEqual([p['stockCode'] for _,p in self.calls],['000001','601390'])

    def test_multi_event_and_rollback(self):
        self.center.client=lambda:lambda k,b:dict(data=[dict(date='2024-06-30',name=i) for i in range(35)])
        self.runjob(self.plan('dividend'))
        self.assertEqual(len(self.query('dividend',offset='30')),5)
        self.center.client=lambda:lambda k,b:dict(data=[dict(date='2024-06-30',stockCode='601668')])
        self.runjob(self.plan('dividend'),'failed')
        self.assertEqual(len(self.query('dividend')),30)
        with patch.object(dc.os,'replace',side_effect=OSError):
            self.center.client=lambda:self.mock
            self.runjob(self.plan('dividend'),'failed')
        self.assertEqual(len(self.query('dividend')),30)

    def test_backup(self):
        self.runjob(self.plan())
        self.center.action(dict(op='backup'))
        self.center.backup_sync.thread.join(5)
        self.assertFalse(self.center.backup_sync.running)
        status=self.center.status()
        self.assertIsNotNone(status['lastBackup'],status['activity'])
        dst=self.back/status['lastBackup']['folder']
        manifest=json.loads((dst/'manifest.json').read_text())['files']
        for k,v in manifest.items():self.assertEqual(dc.digest(dst/k),v['sha256'])
        self.assertEqual(len(manifest),2)
        (self.back/'.backup-target').write_text('wrong')
        self.assertRaises(Issue,self.center.action,dict(op='backup'))
        self.assertTrue(self.query())

    def test_ab_filter(self):
        self.center.client=lambda:lambda k,b:dict(total=2,data=[
          dict(stockCode='601390',name='模拟',market='a'),dict(stockCode='900001',name='模拟B',market='b')])
        j=self.runjob(self.plan('company'))
        self.assertEqual(j['skipped'],1)
        self.assertEqual(self.center.status()['companies'],1)
        self.assertFalse(self.query('company',code='900001'))

    def test_history_range(self):
        self.runjob(self.plan('company'))
        n=self.plan('candlestick',all=True,history=True,lo='1990-01-01')
        with self.center.db() as db:
            parts=db.execute('select code,lo,hi from parts where job=? order by seq',(n,)).fetchall()
        self.assertEqual([x['hi'] for x in parts[:2]],['2024-11-05']*2)
        self.assertEqual(min(x['lo'] for x in parts if x['code']=='601390'),'2007-12-03')
        for code in ('601390','000001'):
            ranges=[(x['lo'],x['hi']) for x in parts if x['code']==code]
            for a,b in zip(ranges,ranges[1:]):self.assertEqual(api.iso(a[0])-api.timedelta(days=1),api.iso(b[1]))
    def test_chain_limits(self):
        ids=[self.plan(k) for k in ('candlestick','dividend','fs','profile')]
        self.center.action(dict(op='start',id=ids[0],chain=ids[1:],confirm=True))
        self.wait()
        for i in ids:self.assertEqual(self.state(i)['state'],'done')
        with self.center.db() as conn:
            calls=[r[0] for r in conn.execute('select ts from calls order by id')]
        self.assertEqual(len(calls),4)
        self.assertTrue(all(b-a>=0.099 for a,b in zip(calls,calls[1:])))
        self.assertEqual(self.center.status()['perMinute'],4)

    def test_cooldown(self):
        self.assertEqual(api.Throttled('16').cooldown,60)
        self.assertEqual(api.Throttled('190').cooldown,190)
        def limited(*args):
            self.center.stop.set()
            raise api.Throttled('90')
        self.center.client=lambda:limited
        self.runjob(self.plan(),'paused')
        with self.center.db() as conn:
            self.assertGreater(conn.execute('select until from throttle').fetchone()[0]-time.time(),85)
    def test_rolling_after_restart(self):
        with self.center.db() as db:
            now=time.time()
            db.executemany("insert into calls(ts,kind) values(?,'fs')",[(now-.2,)]*dc.rate.MAX_SECOND)
        self.center=dc.Center(self.root,self.back,lambda:self.mock)
        with self.center.db() as db:
            self.assertGreater(self.center.pace.delay(db,now,0)[0],.79)
            db.executemany("insert into calls(ts,kind) values(?,'fs')",[(now-40,)]*(dc.rate.MAX_MINUTE-dc.rate.MAX_SECOND))
            self.assertGreater(self.center.pace.delay(db,now,0)[0],19.99)
            self.assertEqual(self.center.pace.delay(db,now+21,0)[0],0)

    def test_ramp_and_recovery(self):
        p=self.center.pace
        with self.center.db() as db:
            self.assertEqual(p.reserve(db,'fs'),0)
            def ok(n,target):
                for _ in range(n):p.success(db,p.generation)
                self.assertEqual(p.status(db)['rate'],target)
            ok(299,10)
            ok(1,11)
            ok(350,12)
            p.slow(db,0,90)
            p.slow(db,0,90)
            p.success(db,0)
            self.assertEqual(p.failures,1)
            self.assertGreaterEqual(p.status(db)['cooldown'],89)
            self.assertEqual(dc.rate.Pace().status(db)['rate'],3)
            self.assertGreater(dc.rate.Pace().reserve(db,'fs'),88)
            ok(59,3)
            ok(1,4)
            ok(360,10)
            p.slow(db,p.generation,60)
            p.slow(db,p.generation,60)
            self.assertGreaterEqual(p.status(db)['cooldown'],119)

    def test_repeated_network_errors(self):
        def bad(k,b):
            self.calls.append(k)
            raise api.Transient('模拟网络异常')
        self.center.client=lambda:bad
        n=self.plan(codes='000001,601390,601668,600000,600001')
        # Simulate time passing during backoff without changing the live database or clock.
        original=self.center.pace.slow
        waits=[]
        def skip(db,*args):
            original(db,*args)
            waits.append(self.center.pace.status(db)['cooldown'])
            db.execute('update throttle set until=0')
        with patch.object(self.center.pace,'slow',skip):
            self.assertEqual(self.runjob(n,'failed')['completed'],0)
        self.assertEqual(waits,[5,20,60])
        self.assertEqual(len(self.calls),3)
        self.assertEqual(self.center.status()['pacing']['inFlight'],0)

    def test_drain_out_of_order(self):
        # Exercise four in-flight failures deterministically, independently of production width.
        workers=patch.object(dc.rate,'WORKERS',4)
        workers.start();self.addCleanup(workers.stop)
        n=self.plan(lo='1990-01-01')
        ready=threading.Event()
        go=threading.Event()
        seen=[]
        def block(k,b):
            seen.append(b['startDate'])
            if len(seen)==4:ready.set()
            go.wait(4)
            if b['startDate']==min(seen):raise api.Denied('模拟失败')
            return self.mock(k,b)
        self.center.client=lambda:block
        self.center.action(dict(op='start',confirm=True,id=n))
        self.assertTrue(ready.wait(4))
        self.assertEqual(self.center.status()['pacing']['inFlight'],4)
        self.center.action(dict(op='pause',id=n))
        go.set()
        self.wait()
        self.assertEqual(self.state(n)['completed'],3)
        self.assertEqual(len(seen),4)
        self.center.engine.close()
        self.center=dc.Center(self.root,self.back,lambda:self.mock)
        j=self.runjob(n)
        self.assertEqual(len(set(b['startDate'] for _,b in self.calls)),j['total'])
        self.assertEqual(len(self.calls),j['total'])
        self.assertEqual(len(self.query()),j['total'])

    def test_shutdown_and_resume_chain(self):
        n=self.plan(codes='601390,601668,600000,000001,600001')
        following=self.plan('dividend')
        ready=threading.Event()
        def slow(k,b):
            ready.set()
            if not self.center.stop.wait(3):raise AssertionError('shutdown timeout')
            return self.mock(k,b)
        self.center.client=lambda:slow
        self.center.action(dict(op='start',confirm=True,id=n,chain=[following]))
        self.assertTrue(ready.wait(3))
        self.center.shutdown()
        self.assertEqual(self.state(n)['state'],'paused')
        self.assertEqual(self.state(n)['completed'],1)
        self.assertEqual(self.state(following)['state'],'queued')
        self.center.engine.close()
        self.center=dc.Center(self.root,self.back,lambda:self.mock)
        self.center.action(dict(op='start',confirm=True,id=n,chain=[following]))
        self.wait()
        self.assertEqual(self.state(n)['state'],'done')
        self.assertEqual(self.state(following)['state'],'done')
        self.assertEqual(len(self.calls),6)

    def test_throttle_all_workers(self):
        n=self.plan(codes='601390,601668,600000,000001,600001')
        sent=[]
        def limited(k,b):
            sent.append(time.monotonic())
            raise api.Throttled('115')
        self.center.client=lambda:limited
        self.center.action(dict(op='start',confirm=True,id=n))
        for _ in range(100):
            if self.center.status()['pacing']['cooldown']>0:break
            time.sleep(.02)
        time.sleep(.5)
        self.center.action(dict(op='pause',id=n))
        self.wait()
        self.assertEqual(len(sent),1)
        self.assertEqual(self.state(n)['completed'],0)
        self.center=dc.Center(self.root,self.back,lambda:self.mock)
        p=self.center.status()['pacing']
        self.assertGreater(p['cooldown'],110)
        self.assertEqual(p['rate'],3)
        self.assertEqual(p['lastError'],'429')

    def auto_run(self,n,*chain):
        self.center.action(dict(op='start',confirm=True,id=n,chain=list(chain),auto=True))
        self.wait()

    def test_dividend_overlap(self):
        old=dict(date='2017-12-26T00:00:00+08:00',dividend=1.5,fsEndDate='2017-09-30')
        new=dict(date='2017-08-01T00:00:00+08:00',dividend=0)
        self.center.client=lambda:lambda k,b:dict(data=[old])
        self.runjob(self.plan('dividend',codes='600309',lo='2017-12-23'))
        self.center.client=lambda:lambda k,b:dict(data=[dict(reversed(list(old.items()))),new])
        n=self.plan('dividend',codes='600309',lo='2014-01-01',hi='2017-12-22')
        self.auto_run(n)
        self.assertEqual(self.state(n)['state'],'done')
        self.assertEqual(self.state(n)['duplicates'],1)
        self.assertEqual(self.state(n)['n'],1)
        self.assertEqual([r['data'] for r in self.query('dividend',code='600309')],[old,new])
        for extra in [[dict(old,dividend=2)],[old,old]]:
            with self.assertRaises(api.BatchIssue):
                self.center.validated('dividend','600309',extra,'2014-01-01','2017-12-22')

    def test_auto_gaps_retry_and_chain(self):
        attempts={}
        def source(k,b):
            if k!='dividend':return self.mock(k,b)
            code=b['stockCode']
            attempts[code]=attempts.get(code,0)+1
            if code=='600000' or code=='600001' and attempts[code]==1:
                return dict(data=[dict(date='2030-01-01')])
            return self.mock(k,b)
        self.center.client=lambda:source
        n=self.plan('dividend',codes='600000,600001,600002')
        child=self.plan()
        self.auto_run(n,child)
        self.assertEqual(attempts,{'600000':2,'600001':2,'600002':1})
        self.assertEqual(self.state(n)['state'],'failed')
        self.assertEqual(self.state(n)['completed'],2)
        self.assertEqual(self.state(n)['gaps'],1)
        self.assertEqual(self.state(child)['state'],'done')
        self.assertFalse(self.query('dividend',code='600000'))
        self.center.client=lambda:self.mock
        self.auto_run(n)
        self.assertEqual(self.state(n)['gaps'],0)
        self.assertEqual(self.state(n)['completed'],3)

    def test_auto_restart_and_pause(self):
        for manual in [True,False]:
            ready=threading.Event()
            def slow(k,b):
                ready.set()
                self.center.stop.wait(3)
                return self.mock(k,b)
            n=self.plan(codes='600000,600001')
            child=self.plan('dividend')
            unconfirmed=self.plan('fs')
            self.center.client=lambda:slow
            self.center.action(dict(op='start',confirm=True,id=n,chain=[child],auto=True))
            self.assertTrue(ready.wait(3))
            if manual:self.center.action(dict(op='pause',id=n))
            self.center.shutdown()
            self.center.engine.close()
            self.center=dc.Center(self.root,self.back,lambda:self.mock)
            self.center.restore_queue()
            self.wait()
            self.assertEqual(self.state(n)['state'],'paused' if manual else 'done')
            self.assertEqual(self.state(child)['state'],'queued' if manual else 'done')
            self.assertEqual(self.state(unconfirmed)['state'],'queued')
            with self.center.db() as c:self.assertFalse(c.execute('select * from auto_queue').fetchall())

    def test_auto_transient(self):
        attempts=[]
        def unreliable(k,b):
            attempts.append(1)
            if len(attempts)<=4:raise api.Transient('模拟断网')
            return self.mock(k,b)
        self.center.client=lambda:unreliable
        n=self.plan()
        reserve=self.center.pace.reserve
        delays=[]
        def skip(db,kind):
            delays.append(self.center.pace.status(db)['cooldown'])
            db.execute('update throttle set until=0')
            return reserve(db,kind)
        with patch.object(self.center.pace,'reserve',skip):self.auto_run(n)
        self.assertEqual(self.state(n)['state'],'done')
        self.assertTrue(all(x in delays for x in [5,20,60,120]))

    def test_reconnect_single_request(self):
        with self.center.db() as db:
            p=self.center.pace
            self.assertEqual(p.reserve(db,'fs'),0)
            p.slow(db,0,None,'HTTP 503',1200)
            self.assertGreater(p.status(db)['cooldown'],1198)
            db.execute('update throttle set until=0')
            p=dc.rate.Pace()
            self.assertEqual(p.reserve(db,'fs'),0)
            p.busy=1
            db.execute('update throttle set until=0')
            self.assertGreater(p.reserve(db,'fs'),0)
            p.success(db,0)
            self.assertFalse(p.status(db)['probing'])
            self.assertEqual(p.reserve(db,'fs'),0)

    def test_old_local_wait_only(self):
        with self.center.db() as db:
            for reason,penalty,delay,expected in [('network',0,900,300),('429',0,900,900),
                                                  ('network',0,700,700),('network',1,900,900)]:
                db.execute('delete from reconnect')
                db.execute('update pacing set rate=3,last_issue=?,penalty=?,fail_at=100',(reason,penalty))
                db.execute('insert or replace into throttle values(1,?)',(100+delay,))
                db.executescript(dc.rate.SCHEMA)
                self.assertEqual(db.execute('select until from throttle').fetchone()[0],100+expected)
                db.execute('update throttle set until=1000')
                db.executescript(dc.rate.SCHEMA)
                self.assertEqual(db.execute('select until from throttle').fetchone()[0],1000)

    def test_auto_denied(self):
        n=self.plan()
        child=self.plan('dividend')
        def denied(k,b):raise api.Denied('模拟权限不足')
        self.center.client=lambda:denied
        self.auto_run(n,child)
        self.center.restore_queue()
        self.assertEqual(self.state(n)['state'],'failed')
        self.assertEqual(self.state(child)['state'],'queued')
        self.assertIsNone(self.center.active)

    @unittest.skipUnless((work/'lxr_public_docs').is_dir(), 'Optional captured public API docs are not shipped')
    def test_public_contracts(self):
        self.assertEqual(len(api.DATASETS),32)
        for k in api.DATASETS:
            params=api.payload(k,'601390','2024-01-01','2024-10-15')
            self.assertNotIn('token',params)
            self.assertNotIn('http',str(params))
        for k,limit in [('fs',128),('fundamental',36)]:
            self.assertLessEqual(len(api.METRICS[k]),limit)
            doc=(work/'lxr_public_docs'/(k+'_non_financial.txt')).read_text('utf8')
            for metric in api.METRICS[k]:
                name=metric[2:-2] if k=='fs' else metric.split('.')[0]
                self.assertIn(' '+name+' ',doc)
        self.assertEqual(api.data_day('2025-01-01T16:00:00Z'),'2025-01-02')
        self.assertRaises(Issue,api.records,'fs','601390',[dict(date='2020-01-01')],'2024-01-01','2024-01-31')

if __name__=='__main__':unittest.main(verbosity=2)
