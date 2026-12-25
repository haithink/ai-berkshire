import sys,unittest,tempfile,threading,time,json
from pathlib import Path
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
work=Path(__file__).resolve().parent
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import market_budget as b,market_service as s,market_facts as f,market_research as r
class ClockTest(unittest.TestCase):
 def test_bjt(self):
    for day,h,m,expected in [(24,8,58,True),(24,8,59,False),(24,9,0,False),(24,11,59,False),(24,12,0,True),(24,13,58,True),(24,13,59,False),(24,14,0,False),(24,17,59,False),(24,18,0,True),(26,10,0,True),(27,15,30,True)]:
        self.assertEqual(b.allowed(datetime(2026,12,day,h,m,tzinfo=b.model.BJT)),expected)
 def test_precision(self):
    self.assertEqual(r.unverified('归母下降27.26%，收入45.18亿',{'F2':'-27.263,45.179'}),[])
    self.assertEqual(r.unverified('归母下降27.26%，收入45.18亿',{'F2':'127.265,245.18'}),['27.26%','45.18亿'])
 def test_version(self):
    a={'code':'000001','notices':[],'price':12,'latest':{'profit':42}}
    self.assertEqual(r.brief_version(a),r.brief_version(dict(a,price=20)))
    self.assertNotEqual(r.brief_version(a),r.brief_version(dict(a,latest={'profit':41})))
class Test(unittest.TestCase):
 def setUp(self):
    self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
    self.db=Path(self.tmp.name)/'fake.db'
    b.setup(self.db)
    self.raw=dict(active='custom',revision='abc',custom=dict(protocol='anthropic',tools=True,base='https://example.com',model='test',rates=b.model.DEFAULT))
    for p in (patch.object(b.model,'read',return_value=self.raw),patch.object(b.deep,'official_profile',return_value='assistant'),patch.object(b,'allowed',return_value=True),patch.object(b.model,'bridge',side_effect=AssertionError('offline only')),patch.object(b.deep,'invoke',side_effect=AssertionError('offline only'))):
        p.start();self.addCleanup(p.stop)
    with b.conn(self.db) as db:
        b.put(db,'enabled',True);b.put(db,'identity',b.identity(self.raw))
    self.body=dict(model='test',messages=[dict(role='user',content='ok')],stream=False,max_tokens=600)
    self.counter=0
    self.account=b.Budget(self.db,lambda:False,self.send)
 def send(self,*args):
    self.counter+=1
    return dict(usage=dict(input_tokens=500,output_tokens=100),stop_reason='end_turn',content=[dict(type='text',text='业务风险')])
 def call(self):return self.account.call('000001','abc','market','a','chat',self.body)
 def test_cache(self):
    self.assertEqual(self.call(),self.call())
    self.assertEqual(self.counter,1)
    with b.conn(self.db) as db:self.assertEqual(b.totals(db)['spent'],900)
 def test_concurrent(self):
    with b.conn(self.db) as db:db.execute("insert into ledger(status,cost) values('ok',?)",(b.CAP-15000,))
    def send(i):
        try:self.account.call(str(i),'v','market','web','search',{});return True
        except b.Wait:return False
    with ThreadPoolExecutor(12) as pool:self.assertEqual(sum(pool.map(send,range(25))),3)
    with b.conn(self.db) as db:self.assertEqual(b.totals(db)['spent'],b.CAP)
 def test_trial(self):
    with b.conn(self.db) as db:db.execute("insert into ledger(status,cost,phase) values('ok',?,'pilot')",(b.TRIAL-1,))
    with self.assertRaises(b.Block):self.account.call('c','v','pilot','web','search',{})
    self.assertEqual(self.counter,0)
 def test_unknown(self):
    def fail(*args):raise TimeoutError()
    self.account.send=fail
    with self.assertRaises(b.Wait):self.call()
    with b.conn(self.db) as db:
        t=b.totals(db);self.assertGreater(t['held'],0);self.assertEqual(t['spent'],t['held'])
    self.account.send=self.send
    with patch.object(b.time,'time',return_value=time.time()+121):self.call()
    with b.conn(self.db) as db:self.assertEqual(b.totals(db)['spent'],t['held']+900)
 def test_rate_limit_window(self):
    def limited(*args):raise b.Issue('第三方平台请求失败（429），平台限流或额度不足。')
    self.account.send=limited
    with patch.object(b.time,'time',return_value=1000):
        with self.assertRaises(b.Missing):self.call()
    with b.conn(self.db) as db:
        held=b.totals(db)['held']
        self.assertGreater(held,0)
        self.assertEqual(b.get(db,'waitUntil'),1120)
    with patch.object(b.time,'time',return_value=1119):
        b.setup(self.db)
        with self.assertRaises(b.Wait):self.call()
    self.account.send=self.send
    with patch.object(b.time,'time',return_value=1120):self.call()
    with b.conn(self.db) as db:
        self.assertEqual(b.totals(db)['spent'],held+900)
        self.assertEqual(b.totals(db)['calls'],2)
 def test_parallel_limits(self):
    with b.conn(self.db) as db:
        for i in range(16):
            with patch.object(b.time,'time',return_value=1000+i):
                db.execute("insert into ledger(status,cost,detail) values('unknown',5000,'HTTP 429')")
                b.cooldown(db,'HTTP 429')
        self.assertTrue(b.get(db,'enabled'))
        self.assertEqual(b.get(db,'waitUntil'),1120)
        self.assertEqual(b.totals(db)['held'],80000)
        with patch.object(b.time,'time',return_value=1121):b.cooldown(db,'请求限流（429）。')
        self.assertEqual(b.get(db,'waitUntil'),1241)
 def test_network_auto(self):
    def down(*a):raise b.Issue('第三方平台请求失败（12），网络连接失败或请求超时。')
    self.account.send=down
    for n in range(7):
        with patch.object(b.time,'time',return_value=1000+n*120):
            with self.assertRaises(b.Wait):self.call()
            with self.assertRaises(b.Wait):self.call()
            with b.conn(self.db) as db:
                self.assertEqual(b.totals(db)['calls'],n+1)
                self.assertTrue(b.get(db,'enabled'))
                self.assertEqual(b.get(db,'waitUntil'),1120+n*120)
    b.setup(self.db)
    self.account.send=self.send
    with patch.object(b.time,'time',return_value=1840):self.call()
    with b.conn(self.db) as db:
        self.assertEqual(b.totals(db)['unknown'],7)
        self.assertEqual(b.totals(db)['held']+900,b.totals(db)['spent'])
        self.assertFalse(b.get(db,'probeOps'))
 def test_probe_parallel(self):
    start=threading.Event();release=threading.Event()
    def sender(*args):
        start.set();release.wait(4)
        return self.send(*args)
    self.account.send=sender
    with b.conn(self.db) as db:b.put(db,'probeOps',['chat'])
    def attempt(i):
        try:self.account.call(str(i),'v','market','role','chat',self.body)
        except b.Wait:return False
        return True
    with ThreadPoolExecutor(16) as pool:
        first=pool.submit(attempt,0)
        self.assertTrue(start.wait(2))
        try:self.assertFalse(any(pool.map(attempt,range(1,16))))
        finally:release.set()
        self.assertTrue(first.result())
    self.assertEqual(self.counter,1)
    self.assertTrue(attempt(2))
 def test_probe_route(self):
    with b.conn(self.db) as db:b.put(db,'probeOps',['chat'])
    self.account.call('000001','v','market','web','search',{})
    with b.conn(self.db) as db:self.assertEqual(b.get(db,'probeOps'),['chat'])
    self.call()
    with b.conn(self.db) as db:self.assertFalse(b.get(db,'probeOps'))
 def test_no_resume_manual(self):
    with b.conn(self.db) as db:
        b.put(db,'enabled',False)
        for _ in range(16):b.cooldown(db,'连接异常')
        self.assertFalse(b.get(db,'enabled'))
    with patch.object(b.time,'time',return_value=time.time()+122):
        with self.assertRaises(b.Wait):self.call()
    self.assertEqual(self.counter,0)
 def test_legacy_network_pause(self):
    with b.conn(self.db) as db:
        db.execute("insert into ledger(status,at,elapsed,op,detail) values('unknown',?,4,'chat','第三方平台请求失败（12），网络连接失败或请求超时。')",(b.stamp(),))
        b.put(db,'waitUntil',time.time()+1800)
        b.put(db,'waitCause','network')
        b.put(db,'block','连续六次费用未知，已暂停以保护预算。')
        b.put(db,'enabled',False)
    b.setup(self.db)
    with b.conn(self.db) as db:
        self.assertFalse(b.get(db,'enabled'))
        self.assertEqual(b.get(db,'probeOps'),['chat'])
        self.assertLessEqual(b.get(db,'waitUntil'),time.time()+124)
 def test_no_auth_retry(self):
    def badkey(*a):raise b.Issue('第三方平台请求失败（401），密钥无效或已过期。')
    self.account.send=badkey
    with self.assertRaises(b.Block):self.call()
    with b.conn(self.db) as db:self.assertFalse(b.get(db,'probeOps'))
 def test_inherit_cooldown(self):
    with b.conn(self.db) as db:
        db.execute("insert into ledger(status,at,elapsed,detail) values('unknown',?,4,'HTTP 429')",(b.stamp(),))
        due=datetime.fromisoformat(db.execute('select at from ledger').fetchone()[0]).timestamp()+124
        b.put(db,'waitUntil',time.time()+1800)
    b.setup(self.db)
    with b.conn(self.db) as db:self.assertEqual(b.get(db,'waitUntil'),due)
 def test_stop(self):
    with patch.object(b,'allowed',return_value=False):
        with self.assertRaises(b.Wait):self.call()
    self.raw['revision']='changed'
    with self.assertRaises(b.Block):self.call()
    self.assertEqual(self.counter,0)
 def test_resume(self):
    with b.conn(self.db) as db:db.execute("insert into ledger(status,cost) values('sending',987)")
    b.setup(self.db)
    with b.conn(self.db) as db:self.assertEqual(b.totals(db)['held'],987)
 def test_symbols(self):
    for x in ['*ST测试','＊ＳＴ 测试','ST新','退市xx','S*STxx']:self.assertTrue(f.flagged(x))
    self.assertFalse(f.flagged('STABLE股份')==False)
    self.assertFalse(f.flagged('中芯国际'))
    import research
    self.assertEqual(research._qq_code('920000'),'bj920000')
 def test_empty(self):
    obj=s.Market(None,None,None,self.db)
    obj.ready=True
    self.assertEqual(obj.status()['total'],0)
    self.assertEqual(obj.listing(),[])
 def test_qc(self):
    self.assertRaises(b.Missing,r.check_output,'评分 80 '+'这是证据[F9]'*20,{'F1'},True)
    self.assertEqual(r.check_output('评分 75 '+'支持[F1]反证[F2]'*10,{'F1','F2'},True),75)
 def test_unsettled_consumes_cap(self):
    with b.conn(self.db) as db:db.execute("insert into ledger(status,cost) values('unknown',?)",(b.CAP-4999,))
    with self.assertRaises(b.Block):self.account.call('000001','abc','deep','fetch','fetch',{})
    self.assertEqual(self.counter,0)
 def test_cross_stage_cap(self):
    with b.conn(self.db) as db:db.execute("insert into ledger(status,cost,phase) values('ok',?,'market')",(b.CAP-10000,))
    self.account.call('000001','abc','pilot','web','search',{})
    self.account.call('000001','deep','deep','filing','search',{})
    with self.assertRaises(b.Block):self.account.call('000001','deep','deep','fetch','fetch',{})
    with b.conn(self.db) as db:self.assertEqual(b.totals(db)['spent'],b.CAP)
 def test_dont_reactivate_failed_pilot(self):
    service=s.Market(None,None,None,self.db)
    with b.conn(self.db) as db:
        for ix in range(30):
            code=f'{ix:06}'
            db.execute("insert into stocks values(?,1,?,'{}',0,'')",(code,json.dumps(dict(version='first'))))
            report=dict(web=[{}],gaps=[])
            db.execute("insert into briefs values(?,'first','pilot',?,'','{}',?,'',0)",(code,'done' if ix<26 else 'gap',json.dumps(report)))
        service.graduate(db)
    with b.conn(self.db) as db:
        self.assertFalse(b.get(db,'enabled'))
        self.assertFalse(b.get(db,'review')['pass'])
        self.assertFalse(b.get(db,'passed'))
 def test_process_lock(self):
    from unittest.mock import Mock
    a=s.Market(Mock(),None,None,self.db)
    other=s.Market(Mock(),None,None,self.db)
    self.addCleanup(a.shutdown);self.addCleanup(other.shutdown)
    a.init()
    with b.conn(self.db) as db:db.execute("insert into ledger(status,cost) values('sending',999)")
    with self.assertRaises(s.Issue):other.init()
    with b.conn(self.db) as db:self.assertEqual(b.totals(db)['sending'],1)
    a.shutdown();other.init()
    with b.conn(self.db) as db:self.assertEqual(b.totals(db)['unknown'],1)
 def test_financial_boundary(self):
    self.account.send=lambda *a:dict(usage={},content=[])
    with self.assertRaises(b.Block):self.call()
    with b.conn(self.db) as db:
        self.assertGreater(b.totals(db)['held'],0)
 def test_deep(self):
    import deep_test as dt
    self.raw['custom'].update(model='deepseek-flash')
    with b.conn(self.db) as db:b.put(db,'identity',b.identity(self.raw))
    def fake(raw,ident,op,body):
        data=dt.online(op,body)
        if op!='chat':return data
        return dict(usage=dict(input_tokens=55,output_tokens=45),stop_reason='end_turn',content=[dict(type='text',text=data['choices'][0]['message']['content'])])
    self.account.send=fake
    with b.conn(self.db) as db:
        db.execute("insert into shortlist values('601668',1,'queued',null,null,'','')")
    with patch.object(dt.dr,'archived_filing',return_value=False),patch.object(dt.dr,'local_filing',return_value=None),patch.object(dt.f,'local_history',return_value=None),patch.object(dt.f,'directory',return_value={'601668':'中国建筑'}),patch.object(dt.f,'extras',dt.fake_extra),patch.object(dt.df,'_ttm',lambda *a:dt.D('1')):
        r.run_full(self.account,{'code':'601668'},{'plan':None},dt.fake_load)
    with b.conn(self.db) as db:
        row=db.execute('select * from shortlist').fetchone()
        self.assertEqual(row['state'],'done')
        self.assertEqual(json.loads(row['report'])['usage']['total_tokens'],500)
        total=b.totals(db)
        self.assertEqual(total['spent'],6*b.deep.TOOL_COST+5*(55+4*45))
        self.assertEqual(total['held'],0)
    r.run_full(self.account,{'code':'601668'},row,dt.fake_load)
    with b.conn(self.db) as db:self.assertEqual(b.totals(db),total)
if __name__=='__main__':unittest.main()
