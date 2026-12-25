"""Offline tests using temporary public data only. Never call paid/model APIs."""
import copy,hashlib,json,unittest,datetime as dt
from decimal import Decimal as D
from unittest.mock import patch
import test_data_center as t
import research as R,local_evidence as le,public_finance as F,deep_research as deep,deep_finance as DF

class LocalEvidence(t.TestCenter):
    def setUp(self):
        super().setUp()
        c=self.center;c.status()
        self.use=patch.object(le,'local_center',return_value=c);self.use.start();self.addCleanup(self.use.stop)
        self.today=dt.date.today()
        self.year=self.today.year-1
        with c.db() as db:db.execute('insert into companies values(?,?,?,?,?)',('603556','测试电力','non_financial','{}',str(self.today)))
        fs=[];more=[]
        self.amount=123456789
        for y in range(self.year-5,self.year+1):
            day=f'{y}-12-31';notice=f'{y+1}-04-10'
            row=dict(date=day+'T00:00:00+08:00',reportDate=notice,reportType='annual_report',stockCode='603556',currency='CNY',
                q=dict(bs=dict(ta=dict(t=1e9),tetoshopc=dict(t=8e8),sc=dict(t=1e6)),ps=dict(toi=dict(t=self.amount),np=dict(t=2e7),npatshaoehopc=dict(t=2e7),beps=dict(t=2)),cfs=dict(ncffoa=dict(t=3e7),cpfpfiaolta=dict(t=1e7))))
            fs.append(dict(day=day,body=json.dumps(row)))
            more.append(dict(day=day,body=json.dumps(dict(row,q=dict(m=dict(wroe=dict(t=.1234),gp_m=dict(t=.45),tl_ta_r=dict(t=.2),np_s_r=dict(t=.1)))))))
        # An unavailable future disclosure must never enter the snapshot.
        fs.append(dict(day=str(self.today),body=json.dumps(dict(row,date=str(self.today),reportDate=str(self.today+dt.timedelta(days=30))))))
        c.store('fs','603556',fs);c.store('fs-more-04','603556',more)
        c.store('equity-change','603556',[dict(day='2000-01-01',body=json.dumps(dict(date='2000-01-01',capitalization=10000000)))])
        c.store('fundamental','603556',[dict(day=str(self.today),body=json.dumps(dict(date=str(self.today),stockCode='603556',pe_ttm=20)))])
        F._extra.clear()
        self.addCleanup(F._extra.clear)
    def test_units_and_dates(self):
        rows,org=le.annual('603556')
        self.assertEqual(rows[0]['revenue'],D('1.23456789'))
        self.assertEqual(rows[0]['roe'],D('12.3400'))
        self.assertEqual(rows[0]['shares'],D(10000000))
        self.assertEqual(rows[0]['fcf'],D('.2'))
        self.assertEqual(le.report_rows('603556')[0][0]['REPORT_DATE'],str(self.year)+'-12-31')
        self.assertEqual(le.history('603556')[self.today],20)
    def test_snapshot_avoids_online_finance(self):
        with patch.object(R,'quotes',return_value=dict(name='测试电力')),patch.object(R,'chart',return_value=[]),patch.object(R,'data',side_effect=AssertionError('must reuse archive')):
            s=R.fetch('603556')
        self.assertEqual(s['annualSource'],'理杏仁本地库')
        self.assertEqual(s['rows'][0]['year'],self.year)
    def test_fallback(self):
        with patch.object(le,'annual',side_effect=OSError),patch.object(R,'quotes',return_value=dict(name='测试电力')),patch.object(R,'chart',return_value=[]),patch.object(R,'data',return_value=[]) as online:
            s=R.fetch('603556')
        self.assertEqual(online.call_count,2)
        self.assertNotIn('annualSource',s)
    def test_local_pdf_verified(self):
        c=self.center
        day=str(self.year+1)+'-04-10'
        url='https://static.cninfo.com.cn/finalpage/'+day+'/1234567890.PDF'
        import lxr_filings as pdf
        path=c.dir/pdf.relative('603556',url)
        path.parent.mkdir(parents=True,exist_ok=True)
        data=b'%PDF-1.7\nexample\n%%EOF';path.write_bytes(data)
        with c.db() as db:
            db.execute('insert into pdf_queue values(?,?,?,?,?,?,?,?,?)',(9,0,'603556',day,f'测试电力{self.year}年年度报告',url,str(path.relative_to(c.dir)).replace('\\','/'),len(data),hashlib.sha256(data).hexdigest()))
        p=dict(code='603556',period=str(self.year)+'-12-31',date=str(self.today),short='测试电力',done={})
        self.assertEqual(len(list(le.available_pdf(p))),1)
        with patch.object(deep.filings,'read_pdf',return_value=f'证券代码：603556 测试电力{self.year}年年度报告 '+('营业收入与现金流。'*100)),patch.object(deep.filings,'download',side_effect=AssertionError('no network')):
            self.assertTrue(deep.archived_filing(p))
        self.assertEqual(len(p['done']['filing']),1)
        path.write_bytes(b'%PDF-1.7\nchanged\n%%EOF')
        self.assertFalse(list(le.available_pdf(dict(p,done={}))))
    def test_safe_latest_and_crosscheck(self):
        reports=le.report_rows('603556')[0]
        with patch.object(le,'report_rows',return_value=(reports,'')),patch.object(F,'data',side_effect=AssertionError('no financial download')),patch.object(F,'sina_report',return_value={}),patch.object(F,'sina_quote',return_value=None),patch.object(F,'pe_data',side_effect=AssertionError('no PE download')):
            # Fixture annual periods can be old in late-year tests. Supply a recent published quarter.
            recent=dict(reports[0],REPORT_DATE=str(self.today.year)+'-09-30',NOTICE_DATE=str(self.today),_requestedThrough=str(self.today))
            with patch.object(le,'report_rows',return_value=([recent],'')):
                extra=F.extras('603556')
        self.assertEqual(extra[0]['_source'],'理杏仁本地库')
        self.assertIn('理杏仁本地库',F.period_info(extra[0],{})[0])
    def test_stale_latest_refreshes_online(self):
        r=dict(le.report_rows('603556')[0][0],_requestedThrough='2000-01-01')
        online=dict(r,REPORT_DATE=str(self.today.year)+'-09-30',NOTICE_DATE=str(self.today))
        online.pop('_source')
        with patch.object(le,'report_rows',return_value=([r],'')),patch.object(F,'data',return_value=[online]) as request:
            self.assertNotIn('_source',F.latest('603556'))
            request.assert_called_once()
    def test_stage_dedup_keeps_review(self):
        p=dict(localPolicy=True,base='原版技能方法与财务证据',skill='earnings-team',queries=dict(filing='q'),
               done=dict(filing=[dict(title='报告',date='2025',url='https://example.org/report',summary='DUPLICATE_START')],fetch='raw filing',
                   role0='ROLE_ZERO'*500,role1='ROLE_ONE'*500,role2='ROLE_TWO'*500,role3='ROLE_THREE'*500,
                   draft='draft included',edit='edited complete report',review='unresolved contradiction'))
        new=deep.chat_body(p,'final','final',100)['messages'][1]['content']
        old=deep.chat_body(dict(p,localPolicy=False),'final','final',100)['messages'][1]['content']
        self.assertIn('edited complete report',new);self.assertIn('unresolved contradiction',new)
        self.assertNotIn('ROLE_ZERO',new);self.assertNotIn('DUPLICATE_START',new)
        self.assertLess(len(new),len(old))
        role=deep.chat_body(p,'role0','role',100)['messages'][1]['content']
        self.assertIn('raw filing',role)

if __name__=='__main__':unittest.main()
