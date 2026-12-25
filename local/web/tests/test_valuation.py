from pathlib import Path
from unittest.mock import patch
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import valuation as v
from decimal import Decimal as D
from datetime import date
class Tests(unittest.TestCase):
 def setUp(self):
  self.hist=[('2026-12-18',D('10'),D('10'),D('1'),D('0.05'))]*900
  self.sample='home',[('2026-09-30',{'reportDate':'2026-10-30'})],self.hist,[('2026-09-30',{})],[],'2026-12-18'
 def evaluate(self,price,warning='',today='2026-12-21'):
  def mock(*args):
   if warning:args[-1]['warnings'].append(warning)
   return list(map(D,['8','10','12']))
  with patch.object(v,'dataset',return_value=self.sample),patch.object(v,'scenario',mock):
   return v.evaluate(None,'600000',price,today,date.fromisoformat(today))
 def test_boundaries(self):
  for i,p in enumerate([7.49,7.50,9,11,12.50]):
   r=self.evaluate(p)
   self.assertEqual(i,r['zoneIndex'])
   self.assertEqual(r['margin'],100-D(str(p))*10)
 def test_warning(self):
  r=self.evaluate(8,'data')
  self.assertEqual(r['zone'],'仅情景参考')
  self.assertIsNone(r['margin'])
  self.assertNotIn('cuts',r)
  self.assertEqual(r['cheap'],100)
 def test_stale(self):
  r=self.evaluate(None,today='2027-01-04')
  self.assertIsNone(r['cheap'])
  self.assertNotIn('values',r)
 def test_negative(self):
  r=v.metrics([('',10,D(-5),D('1'),None)]+self.hist,D(8))
  self.assertIsNone(r['pe']['rank'])
  self.assertEqual(r['pe']['n'],900)
  self.assertEqual(r['pb']['value'],D('0.8'))
  self.assertIsNone(v.metrics(self.hist[:239],D(8))['pb']['rank'])
 def test_finance(self):
  self.assertEqual(v.rounded(v.dcf(D(1),D(0),D('.1'),D(0))),D(10))
  self.assertRaises(v.Gap,v.dcf,D(1),D(0),D('.1'),D('.1'))
  self.assertEqual(v.dividend([('',dict(dividend=D('1.25'),fsEndDate='2025-12-31',status=s)) for s in ['implemented','proposed']],2025),D('1.25'))
 def test_invalid(self):
  for code in ['12345','1'*7,'../123','600036,','SH600036']:
   self.assertRaises(v.Issue,v.batch,None,code,{})
 def test_missing(self):
  with patch.object(v,'dataset',side_effect=v.Gap('缺失')):
   self.assertEqual(v.batch(None,'600036',{})['600036']['zone'],'暂缺估值')
if __name__=='__main__':unittest.main()
