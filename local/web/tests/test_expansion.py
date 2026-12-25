import test_data_center as t, unittest,json
from datetime import date
import lxr_expand as x
import lxr_api as api

class Expansion(unittest.TestCase):
    setUp=t.TestCenter.setUp
    plan=t.TestCenter.plan
    cleanup=t.TestCenter.cleanup
    wait=t.TestCenter.wait
    state=t.TestCenter.state
    query=t.TestCenter.query
    mock=t.TestCenter.mock
    runjob=t.TestCenter.runjob
    def test_pdf(self):
        self.center.status()
        import lxr_filings as pdf,io
        from unittest.mock import patch
        url='https://static.sse.com.cn/disclosure/listedinfo/announcement/c/new/2025-06-01/601390_A.pdf'
        self.assertFalse(pdf.official(url.replace('sse.com.cn','sse.com.cn.invalid')))
        self.assertFalse(pdf.official(url.replace('new/','../')))
        self.center.store('announcement','601390',[{'day':'2025-06-01','body':json.dumps(dict(
            linkUrl=url,linkText='测试公司2024年年度报告',types=['fs_full']))}])
        with self.center.db() as db:
            job=pdf.plan(self.center,db,['601390'],'2021-12-21','2026-12-20')
        raw=io.BytesIO(b'%PDF-1.7\nexample\n%%EOF')
        raw.status=200
        raw.headers={}
        alternate='https://static.cninfo.com.cn/finalpage/2025-06-01/1212345678.PDF'
        with patch.object(pdf,'_cninfo_pdf',return_value=(alternate,)),patch.object(pdf,'build_opener') as build:
            build.return_value.open.return_value=raw
            self.runjob(job)
        self.assertEqual(build.return_value.open.call_args.args[0].full_url,alternate)
        self.assertEqual(self.query('archive-pdf')[0]['data']['link'],alternate)
        self.assertEqual(self.center.status()['inventory'][0]['n'],1)

    def test_full(self):
        self.runjob(self.plan('company'))
        old=self.plan('volatility')
        with self.center.db() as db:
            ids=x.schedule(db,[old],date(2024,1,1),date(2025,11,30))
            with self.assertRaises(t.Issue):x.schedule(db,[old],date(2024,1,1),date(2025,11,30))
            self.assertTrue(x.blocked(db))
        with self.assertRaises(t.Issue):self.center.action(dict(op='start',id=ids[0],confirm=True))
        def invoke(k,b):
            if k=='company':
                return dict(total=1,data=[dict(stockCode='000002',name='退市模拟',market='a',ipoDate='2000-01-01',delistedDate='2025-06-25',fsTableType='non_financial')])
            self.calls.append((k,b))
            if k in ('indices','industries'):return dict(data=[dict(stockCode='C9999',name='模拟')])
            return dict(data=[dict(date=b['endDate'],value=1)])
        self.center.client=lambda:invoke
        self.center.action(dict(op='start',id=old,confirm=True,auto=True,chain=ids))
        self.wait()
        status=self.center.status()
        for j in status['jobs']:
            if j['kind'] in ('value-more-09','value-more-10'):continue
            self.assertEqual(j['state'],'done',j)
        self.assertFalse(status['expansion']['blocked'])
        self.assertTrue(any(k=='fs/bank' and 'q.m.nim.t' in b['metricsList'] for k,b in self.calls))
        self.assertTrue(self.query('retired-list',code='000002'))
        self.assertTrue(self.query('retired-price',code='000002'))
        self.assertTrue(self.query('fs-core',code='000001'))
        self.assertEqual(self.query('history-industries')[0]['day'],'2024-12-31')
        self.assertTrue(any(k=='candlestick' and b.get('adjustForwardDate')=='2025-12-01' for k,b in self.calls))
    def test_metrics(self):
        for form,cat in x.CAT.items():
            fs=[];vals=[]
            for kind,mapping in x.PLAN.items():
                metrics=mapping.get(form,[])
                self.assertLessEqual(len(metrics),128 if kind.startswith('fs') else 36)
                (fs if kind.startswith('fs') else vals).extend(metrics)
            self.assertEqual(len(fs),len(set(fs)))
            self.assertEqual(len(vals),len(set(vals)))
            self.assertTrue(set('q.'+k+'.t' for k in cat['fields'])<=set(fs))
            self.assertTrue(set(cat['values'])<=set(vals))
            self.assertEqual(len(vals),len(cat['values'])+len(cat['stats'])*6*8)
    def test_dividend(self):
        r=dict(date='1990-12-31',fsEndDate='1990-12-31',dividend=.3,dividendAmount=14550000,currency='CNY',exDate='1991-05-02',status='implemented')
        self.center.client=lambda:lambda k,b:dict(data=[dict(r,annualNetProfit=70875000,annualNetProfitDividendRatio=.2053)])
        self.runjob(self.plan('dividend',codes='000001',lo='1990-12-30',hi='1999-01-01'))
        def check(*rows):return self.center.validated('dividend','000001',list(rows),'1990-01-01','1990-12-29')
        self.assertEqual(check(r),([],1))
        for rows in [[dict(r,dividend=.2)],[r,r],[dict(r,annualNetProfit=1)]]:
            with self.assertRaises(api.BatchIssue):check(*rows)
        self.assertEqual(self.query('dividend',code='000001')[0]['data']['annualNetProfit'],70875000)
if __name__=='__main__':unittest.main(verbosity=2)
