"""Offline index archive contract tests, including reviewed DeepSeek boundary suggestions."""
import json,unittest,datetime as dt,tempfile
from unittest.mock import patch
import test_data_center as t
import lxr_index as idx,lxr_api as api

class IndexArchive(unittest.TestCase):
 setUp=t.TestCenter.setUp
 cleanup=t.TestCenter.cleanup
 wait=t.TestCenter.wait
 state=t.TestCenter.state
 def directory(self):
  return [dict(stockCode='980022',name='虚构机器人',areaCode='cn',currency='CNY',
               fsTableType='non_financial',launchDate='2024-02-01',market='a')]
 def seed(self):
  c=self.center;c.status()
  with c.db() as db:idx.directory(db,dict(job=999),dict(data=self.directory()))
 def job(self,kind,code='980022',lo='2024-02-01',hi='2024-03-15'):
  return self.center.plan(dict(kind=kind,codes=code,lo=lo,hi=hi))['id']
 def runjob(self,j):
  self.center.action(dict(op='start',id=j,confirm=True,auto=True))
  self.wait();return self.state(j)
 def test_delegate_windows(self):
  d=dt.date(2040,3,15)
  self.assertEqual(idx.history_windows(d,d),[(d,d)])
  for bad in (0,-1,True,1.5):
   with self.assertRaises(ValueError):idx.history_windows(d,d,bad)
  lo,hi=dt.date(2040,1,1),dt.date(2040,1,10)
  self.assertEqual(idx.history_windows(lo,hi,5),[(dt.date(2040,1,6),hi),(lo,dt.date(2040,1,5))])
  self.assertEqual(idx.month_ends(dt.date(2039,12,15),dt.date(2040,3,10)),
                   [dt.date(2040,3,10),dt.date(2040,2,29),dt.date(2040,1,31),dt.date(2039,12,31)])
  self.assertEqual(idx.month_ends(dt.date(2040,4,1),dt.date(2040,4,30)),[dt.date(2040,4,30)])
  self.assertEqual(idx.month_ends(d,d),[d])
 def test_directory_isolation_and_plan(self):
  c=self.center;c.status()
  with c.db() as db:
   db.execute("insert into companies values('000300','虚构股票','non_financial','{}','today')")
   p=idx.plan(c,db,dict(lo='2024-02-01',hi='2024-03-15'))
   part=db.execute('select * from parts where job=?',(p['id'],)).fetchone()
   idx.directory(db,part,dict(data=self.directory()))
   self.assertEqual(db.execute('select name from companies').fetchone()[0],'虚构股票')
   self.assertEqual(db.execute('select count(*) from index_directory').fetchone()[0],1)
   first=db.execute("select p.code from parts p join jobs j on p.job=j.id where j.kind='index-fundamental' order by p.seq limit 1").fetchone()[0]
   self.assertEqual(first,'980022')
   self.assertGreater(p['jobs'],40)
   self.assertEqual(db.execute("select count(*) from parts p join jobs j on p.job=j.id where j.kind='index-constituents'").fetchone()[0],2)
   with self.assertRaises(t.Issue):idx.plan(c,db,dict(lo='2024-02-01',hi='2024-03-15'))
 def test_series_isolation_query_and_empty(self):
  self.seed();c=self.center
  c.store('candlestick','980022',[dict(day='2024-03-15',body='{"close":999}')])
  c.client=lambda:lambda route,b:dict(data=[dict(date=b['endDate'],close=12)])
  j=self.job('index-price')
  self.assertEqual(self.runjob(j)['state'],'done')
  q=c.query(dict(kind='index-price',code='980022',lo='2024-01-01',hi='2024-12-31'))
  self.assertEqual(q['rows'][0]['data']['close'],12)
  self.assertNotEqual(c.file('index-price','980022'),c.file('candlestick','980022'))
  self.assertIn('999',c.sql().execute('select body from read_parquet(?)',[str(c.file('candlestick','980022'))]).fetchone()[0])
  c.client=lambda:lambda *_:dict(data=[])
  j=self.job('index-price')
  self.assertEqual(self.runjob(j)['empty'],1)
  self.assertEqual(c.query(dict(kind='index-price',code='980022',lo='2024-01-01',hi='2024-12-31'))['rows'][0]['data']['close'],12)
 def test_members_and_weights_identity(self):
  p=dict(stockCode='980022',constituents=[dict(stockCode='600001')])
  rows,_=idx.records('index-constituents','980022',[p],'2024-02-29','2024-02-29')
  self.assertEqual(rows[0]['day'],'2024-02-29')
  w=dict(stockCode='600001',date='2024-02-29',weighting=.02)
  rows,_=idx.records('index-weightings','980022',[w],'2024-02-01','2024-03-01')
  self.assertEqual(json.loads(rows[0]['body'])['indexCode'],'980022')
  self.assertEqual(json.loads(rows[0]['body'])['stockCode'],'600001')
  for bad in [dict(w,weighting=2),dict(w,date='2025-01-01'),dict(w,stockCode='../x')]:
   with self.assertRaises(t.Issue):idx.records('index-weightings','980022',[bad],'2024-02-01','2024-03-01')
  missing=dict(stockCode=None,date='2024-02-29',weighting=.02)
  rows,_=idx.records('index-weightings','980022',[missing],'2024-02-01','2024-03-01')
  self.assertEqual(json.loads(rows[0]['body'])['sourceCodeMissing'],1)
  sample=dict(stockCode='980022',constituents=[dict(stockCode=None,areaCode='us')])
  rows,_=idx.records('index-constituents','980022',[sample],'2024-02-29','2024-02-29')
  self.assertEqual(json.loads(rows[0]['body'])['sourceCodeMissing'],1)
  with self.assertRaises(t.Issue):idx.records('index-fundamental','980022',[dict(stockCode='000300',date='2024-02-29')],'2024-02-01','2024-03-01')
  with self.assertRaises(t.Issue):idx.records('index-fs-01','980022',[dict(stockCode='980022',date='2024-02-29')],'2024-02-01','2024-03-01')
 def test_cross_market_members_roundtrip(self):
  self.seed();c=self.center
  codes=['BZ','PDD','TAL','TME','YMM','00136','600001','A','BRK.B','BRK-B']
  members=[dict(stockCode=x,areaCode='us' if x.isalpha() else 'hk') for x in codes]
  weights=[dict(stockCode=x,date='2024-02-29',weighting=.01) for x in codes]
  def data(route,b):
   return dict(data=[dict(stockCode='980022',constituents=members)] if route.endswith('/constituents') else weights)
  c.client=lambda:data
  for kind in ('index-constituents','index-weightings'):
   j=self.job(kind,lo='2024-02-29',hi='2024-02-29')
   self.assertEqual(self.runjob(j)['state'],'done')
   q=c.query(dict(kind=kind,code='980022'))
   stored=q['rows'][0]['data']['constituents'] if kind=='index-constituents' else [r['data'] for r in q['rows']]
   self.assertEqual({r['stockCode'] for r in stored},set(codes))
   if kind=='index-weightings':self.assertTrue(all(r['weighting']==.01 for r in stored))
  for x in ['../x','A/B','A..B','A B','PDD_','aapl','A'*13]:
   member=dict(stockCode=x)
   with self.assertRaises(t.Issue):idx.records('index-constituents','980022',[dict(stockCode='980022',constituents=[member])],'2024-02-29','2024-02-29')
   with self.assertRaises(t.Issue):idx.records('index-weightings','980022',[dict(member,date='2024-02-29',weighting=.01)],'2024-02-29','2024-02-29')
 def test_missing_identity_is_audited(self):
  self.seed();c=self.center
  c.client=lambda:lambda *_:dict(data=[dict(date='2024-02-29',weighting=.04)])
  job=self.job('index-weightings',lo='2024-02-29',hi='2024-02-29')
  self.assertEqual(self.runjob(job)['state'],'done')
  rows=c.query(dict(kind='index-weightings',code='980022'))['rows']
  self.assertEqual(rows[0]['data']['weighting'],.04)
  self.assertEqual(rows[0]['data']['sourceCodeMissing'],1)
  self.assertNotIn('stockCode',rows[0]['data'])
  with c.db() as db:
   note=db.execute("select details from download_notes where job=? and note like '来源记录缺少样本代码%'",(job,)).fetchone()
   self.assertEqual(json.loads(note[0])['count'],1)
 def test_real_response_symbols(self):
  import pathlib
  fixture=pathlib.Path(__file__).parent
  for name,kind in [('constituent-weightings','index-weightings'),('constituents','index-constituents')]:
   source=fixture/(name+'-930604.json')
   if not source.exists():continue
   rows=json.loads(source.read_text('utf8'))['data']
   parsed,_=idx.records(kind,'930604',rows,'2025-12-24','2026-12-23')
   self.assertEqual(len(parsed),len(rows))
   for row,saved in zip(rows,parsed):
    restored=json.loads(saved['body'])
    for key,value in row.items():self.assertEqual(restored[key],value)
 def test_live_snapshot_and_empty(self):
  self.seed();c=self.center
  c.client=lambda:lambda *_:dict(data=[dict(stockCode='159999',name='虚构基金')])
  j=self.job('index-tracking-fund')
  self.assertEqual(self.runjob(j)['state'],'done')
  q=c.query(dict(kind='index-tracking-fund',code='980022'))
  self.assertEqual(q['rows'][0]['day'],str(api.today()))
  self.assertEqual(q['rows'][0]['data']['funds'][0]['stockCode'],'159999')
  c.client=lambda:lambda *_:dict(data=[])
  j=self.job('index-tracking-fund')
  self.assertEqual(self.runjob(j)['state'],'done')
  q=c.query(dict(kind='index-tracking-fund',code='980022'))
  self.assertEqual(q['rows'][0]['data']['funds'],[])
 def test_metric_caps_and_route_allowlist(self):
  self.assertTrue(all(len(v)<=36 for v in idx.METRICS.values()))
  self.assertTrue(all(len(v)<=100 for group in idx.FS.values() for v in group.values()))
  self.assertFalse(set(idx.UNAVAILABLE)&{m for group in idx.METRICS.values() for m in group})
  for kind in idx.NAMES:
   form='non_financial'
   if kind in idx.FS:form=next(iter(idx.FS[kind]))
   route,b=idx.route(kind,dict(code='980022',lo='2024-01-01',hi='2024-03-01'),form)
   self.assertIn(route,api.INDEX_ROUTES)
 def test_incremental_and_resume(self):
  self.seed();c=self.center;c.client=lambda:lambda route,b:dict(data=[dict(date=b['endDate'],close=12)])
  j=self.job('index-price');self.runjob(j)
  j=c.plan(dict(kind='index-price',codes='980022',lo='2024-01-01',hi='2024-03-25',mode='update'))['id']
  with c.db() as db:
   self.assertEqual(db.execute('select lo from parts where job=?',(j,)).fetchone()[0],'2024-03-05')
   db.execute('insert or replace into auto_queue values(1,?)',(json.dumps([j]),))
   db.execute("update jobs set state='paused' where id=?",(j,))
  c.restore_queue();self.wait()
  self.assertEqual(self.state(j)['state'],'done')
 def test_catalog_failure_does_not_fake_completion(self):
  c=self.center;c.status()
  with c.db() as db:p=idx.plan(c,db,dict(lo='2024-02-01',hi='2024-03-15'))
  c.client=lambda:lambda *_:(_ for _ in ()).throw(api.Rejected('forbidden'))
  c.action(dict(op='start',id=p['id'],chain=p['chain'],confirm=True,auto=True))
  self.wait()
  self.assertEqual(self.state(p['id'])['state'],'failed')
  self.assertTrue(all(self.state(j)['state']=='queued' for j in p['chain']))
 def test_alphanumeric_and_seven_digit_codes(self):
  c=self.center;c.status()
  rows=[dict(stockCode=code,name='虚构指数',areaCode='cn',currency='HKD',fsTableType='hybrid') for code in ['H11140','1000002','CN5075']]
  with c.db() as db:idx.directory(db,dict(job=999),dict(data=rows))
  for r in rows:
   self.assertTrue(c.file('index-price',r['stockCode']).name.startswith(r['stockCode']))
   route,_=idx.route('index-price',dict(code=r['stockCode'],lo='2024-01-01',hi='2024-02-01'))
   self.assertEqual(route,'index/candlestick')
   c.query(dict(kind='index-price',code=r['stockCode']))
  with self.assertRaises(t.Issue):c.file('index-price','../escape')
  rows,_=idx.records('index-fs-01','H11140',[dict(stockCode='H11140',date='2024-01-31',currency='CNY')],'2024-01-01','2024-02-01','HKD')
  self.assertEqual(json.loads(rows[0]['body'])['currency'],'CNY')
  self.assertEqual(json.loads(rows[0]['body'])['indexCurrency'],'HKD')

if __name__=='__main__':unittest.main()
