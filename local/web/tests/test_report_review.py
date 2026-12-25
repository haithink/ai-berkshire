"""Offline tests for the local, non-destructive audit view."""
import pathlib,sys,unittest,json
from unittest.mock import patch
base=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(base))
import report_review as rr
from deep_finance import audit_report

class T(unittest.TestCase):
    def setUp(self):
        self.r=dict(code='600001',name='示例',created='2026-12-20 12:00:00',skill='investment-team',
          ledger=[dict(key=x,ok=True) for x in ['role0','role1','role2','role3','final']],quality='部分完成',
          usage={'searches':3},gaps=['乐观情景容量未通过验算','数值抽检 REVIEW'],
          parts=[['终稿','**本期营收：1,000.00 亿元**\n本期归母净利润：−1.00 亿元\n快照股价：8.00 元'],
          ['公开行情及财务数据','公开\n腾讯行情 2026-12-18 16:01:00 · 股价 8.00 元\n最新可得定期报告 · 2026-09-30 三季报'],
          ['S1 公告原文节选','内容']])
    def test_clean(self):
        text='2026 年\n| 激进型 | 2027 | 20元 |\n评分：9.5\n估值 · 依据：1.67\n本期营收：300万元\n'+self.r['parts'][0][1]
        self.assertEqual([(label,float(v)) for label,v,i in rr.core_points(text)],[('本期营收',1000),('本期归母净利润',-1),('快照股价',8)])
        self.assertEqual(audit_report('评分：9',{},1)[0],'REVIEW')
        self.assertEqual(audit_report(text,{'本期营收':['20','20']},1)[0],'FAIL')
    def test_check(self):
        fs={'2026-09-30':dict(q={'ps':{'toi':{'t':100000000010},'npatshaoehopc':{'t':-100000000}}},reportDate='2026-10-20')}
        with patch.object(rr,'local_rows',side_effect=lambda c,k,t,d:fs if t=='fs' else {'2026-12-18':dict(close=7)}):
            v=rr.review(self.r,None)
            self.assertEqual([x['status'] for x in v['rows']],['match','match','diff'])
            self.assertIn('研究已完成',v['stages'])
            self.assertTrue(v['notes'])
            fs['2026-09-30']['reportDate']='2027-01-01'
            self.assertEqual(rr.review(self.r,None)['rows'][0]['status'],'pending')
    def test_missing(self):
        before=json.dumps(self.r)
        v=rr.review(self.r,None)
        self.assertTrue(all(x['status']=='pending' for x in v['rows']))
        self.assertEqual(json.dumps(self.r),before)
        self.r['ledger'].pop(0)
        self.assertNotIn('研究已完成',rr.review(self.r,None)['stages'])
    def test_bands(self):
        vals=rr.bands('| 激进型 | a | 1—2 元/股 |\n| 稳健型 | b | —（观察区1–2元） |\n| 保守型 | c | 1–3 美元 |')
        self.assertEqual([x['valid'] for x in vals],[True,False,False])
    def test_ratios(self):
        self.r['parts'][1][1]=self.r['parts'][1][1].replace('8.00 元','8.00 元，PB 2.51 倍')+'\n东方财富 2026-12-17 · 滚动 PE（TTM）20.47 倍'
        def lookup(center,code,kind,days):
            if kind!='fundamental':return {}
            self.assertEqual(days,{'2026-12-17','2026-12-18'})
            return {'2026-12-17':{'pe_ttm':19.1576},'2026-12-18':{'pb':2.508,'pe_ttm':20.47}}
        with patch.object(rr,'local_rows',side_effect=lookup):
            pe,pb=rr.review(self.r,None)['rows'][-2:]
            self.assertEqual((pe['status'],pe['actual'],pe['day']),('diff','19.1576','2026-12-17'))
            self.assertEqual((pb['status'],pb['actual'],pb['day']),('match','2.508','2026-12-18'))
    def test_scope(self):
        v=self.r['parts'][1][1].replace('16:01:00','11:01:00')
        items,intra=rr.claims(self.r,self.r['parts'][0][1],v)
        self.assertTrue(intra)
        self.assertNotIn('快照股价',[r[0] for r in items])
        self.assertFalse(rr.batch(None,None,'0'*23+'?'))
if __name__=='__main__':unittest.main(verbosity=2)
