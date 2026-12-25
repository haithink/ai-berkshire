import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import unittest,tempfile,json,math
from pathlib import Path
from datetime import datetime
from unittest.mock import patch
from paper_store import db,BJT,get
from paper_service import Paper
from paper_metrics import metrics
from paper_engine import buy
class Fake:
    def __init__(self):
        self.days=['2026-12-24','2026-12-25']
        self.fail=set();self.calls=0
    def calendar(self,end):return [x for x in self.days if x<=end]
    def bars(self,code,ex,kind,start,end):
        self.calls+=1
        if code in self.fail:raise OSError('temporary missing')
        out=[]
        for j,dt in enumerate(self.days):
            if start<=dt<=end:
                out.append(dict(day=dt,open=10+j,close=9+j,high=11+j,low=8+j,volume=100000,aopen=10+j,aclose=9+j,source='test'))
        return out
def screen():
    return dict(stocks=dict(day='2026-12-24',rows=[
        dict(code='600000',name='甲',margin=30),
        dict(code='000001',name='乙',margin=20)]),
        indices=dict(day='2026-12-23',fundDay='2026-12-24',rows=[
        dict(code='I',name='指数',score=10,asof='2026-12-24',etfs=[['510000','基金',10]])]))
class Tests(unittest.TestCase):
    def test_metrics(self):
        self.assertAlmostEqual(metrics([80],100)['mdd'],.2)
        self.assertIsNone(metrics([80],100)['annual'])
        self.assertAlmostEqual(metrics([110,99],100)['mdd'],.1)
        self.assertEqual(metrics([100]*252,100)['annual'],0)
        for vals,initial in [([math.inf],100),([100],math.nan),([0],100),([],100),([True],100)]:
            with self.assertRaises(ValueError):metrics(vals,initial)
    def test_trade(self):
        a=buy(10000,10,1000,10.1,9.9)
        self.assertEqual(a['shares'],900)
        self.assertLessEqual(a['spent'],10000)
        self.assertEqual(a['fee'],5)
        self.assertIsNone(buy(10000,10,0,10.1,9.9))
        self.assertIsNone(buy(10000,10,1000,10,10))
    def test_forward_restart_gap_idempotency(self):
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/'paper.sqlite3';feed=Fake();p=Paper(path,feed,screen)
            with patch('paper_service.now',return_value=datetime(2026,12,25,16,45,tzinfo=BJT)):
                p.run()
            self.assertFalse(p.status()['groups'][0]['metrics']['days'])
            self.assertEqual(feed.calls,0)
            with db(path) as c:
                self.assertEqual(c.execute('select count(*) from picks').fetchone()[0],5)
                original=c.execute('select created from cohorts limit 1').fetchone()[0]
                self.assertEqual(c.execute('select count(*) from orders').fetchone()[0],0)
            feed.days+=['2026-12-28']
            with patch('paper_service.now',return_value=datetime(2026,12,28,16,30,tzinfo=BJT)):
                p.run()
            st=p.status();self.assertEqual(st['groups'][0]['metrics']['days'],1)
            self.assertEqual(st['groups'][0]['metrics']['quality'],'完整')
            with db(path) as c:
                orders=[tuple(v) for v in c.execute('select cohort,code,day,body from orders order by cohort,code')]
                self.assertTrue(all(r[2]>'2026-12-25' for r in orders))
                self.assertEqual(len(orders),5)
                first=[tuple(v) for v in c.execute('select * from nav order by cohort,day')]
            with patch('paper_service.now',return_value=datetime(2026,12,28,16,50,tzinfo=BJT)):p.run()
            with db(path) as c:self.assertEqual(first,[tuple(v) for v in c.execute('select * from nav order by cohort,day')])
            feed.days+=['2026-12-29'];feed.fail={'600000'}
            with patch('paper_service.now',return_value=datetime(2026,12,29,16,50,tzinfo=BJT)):p.run()
            g=p.status()['groups'][0]
            self.assertEqual(g['metrics']['quality'],'有缺口')
            self.assertEqual(g['metrics']['excess'],{})
            self.assertGreater(g['metrics']['last']['total'],0)
            feed.fail.clear()
            p2=Paper(path,feed,lambda:(_ for _ in ()).throw(AssertionError('seed changed')))
            p2.seed()
            with db(path) as c:self.assertEqual(original,c.execute('select created from cohorts limit 1').fetchone()[0])
            with patch('paper_service.now',return_value=datetime(2026,12,29,16,55,tzinfo=BJT)):p.run()
            g=p.status()['groups'][0]
            self.assertEqual(g['metrics']['quality'],'完整')
            self.assertIn('csi300',g['metrics']['excess'])
            with db(path) as c:
                self.assertEqual(orders,[tuple(v) for v in c.execute('select cohort,code,day,body from orders order by cohort,code')])
                self.assertEqual(c.execute('pragma integrity_check').fetchone()[0],'ok')
            self.assertGreater(len(list((path.parent/'Recovery').glob('*.sqlite3'))),0)
            self.assertTrue(p.export().decode('utf-8-sig').startswith('组合,日期'))
if __name__=='__main__':unittest.main(verbosity=2)
