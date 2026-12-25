"""Offline integrity tests for authorized recovery and transparent completion."""
import json,unittest
from unittest.mock import patch
import test_data_center as t
import lxr_api as api,lxr_expand as expand,lxr_recovery as recovery

class Recovery(t.TestCenter):
    def test_close_preserves_real_count(self):
        j=self.plan()
        with self.center.db() as db:
            db.execute('insert into batch_gaps values(?,?,?)',(j,0,'signed copy unavailable'))
        self.center.action(dict(op='finish',id=j,confirm=True))
        self.center.action # closure is idempotent through the helper
        with self.center.db() as db:
            recovery.finish(db,j,'same')
            state=db.execute('select state,completed,total from jobs where id=?',(j,)).fetchone()
            self.assertEqual(tuple(state),('done',0,1))
            self.assertEqual(db.execute('select state from parts where job=?',(j,)).fetchone()[0],'waived')
            self.assertEqual(db.execute('select msg from batch_gaps where job=?',(j,)).fetchone()[0],'signed copy unavailable')
        x=self.state(j)
        self.assertEqual((x['gaps'],x['closedGaps']),(0,1))
        details=self.center.recovery_details(dict(id=str(j)))
        self.assertEqual(details['rows'][0]['reason'],'signed copy unavailable')
        self.assertRaises(t.Issue,self.center.action,dict(op='start',id=j,confirm=True))
    def test_authorized_recovery(self):
        j=self.plan()
        self.center.client=lambda:lambda *_:(_ for _ in ()).throw(api.BatchIssue('unavailable'))
        self.center.action(dict(op='start',id=j,confirm=True,auto=True,resolveGaps=True))
        self.wait()
        x=self.state(j)
        self.assertEqual((x['state'],x['completed'],x['closedGaps']),('done',0,1))
        self.assertEqual(len(self.center.recovery_details(dict(id=str(j)))['rows']),1)
    def test_unapproved_recovery_keeps_gap(self):
        j=self.plan()
        self.center.client=lambda:lambda *_:(_ for _ in ()).throw(api.BatchIssue('unavailable'))
        self.center.action(dict(op='start',id=j,confirm=True,auto=True))
        self.wait()
        x=self.state(j)
        self.assertEqual((x['state'],x['closedGaps'],x['gaps']),('failed',0,1))
    def test_disk_failure_remains_failed(self):
        j=self.plan()
        self.center.client=lambda:lambda *_:(_ for _ in ()).throw(OSError('disk'))
        self.center.action(dict(op='start',id=j,confirm=True,auto=True,resolveGaps=True))
        self.wait()
        x=self.state(j)
        self.assertEqual((x['state'],x['closedGaps']),('failed',0))
    def test_boundaries_and_metrics(self):
        j=self.plan()
        with self.center.db() as db:
            db.execute("update jobs set kind='value-more-08' where id=?",(j,))
            db.execute("insert into batch_gaps values(?,?,?)",(j,0,'返回区间外日期 2023-12-31'))
            recovery.prepare(db,j)
            # Must not widen earlier than the overall job range.
            self.assertEqual(db.execute('select lo from parts where job=?',(j,)).fetchone()[0],'2024-01-01')
            db.execute("update jobs set lo='2023-01-01' where id=?",(j,))
            recovery.prepare(db,j)
            self.assertEqual(db.execute('select lo from parts where job=?',(j,)).fetchone()[0],'2023-12-31')
        self.assertGreater(self.state(j)['missingFields'],0)
        part=dict(code='000006',lo='2020-01-01',hi='2024-01-01')
        _,b=expand.request('value-more-08',part,'non_financial','1991-01-01','2024-01-01')
        self.assertFalse(any(m.startswith('dyr.') and m.endswith('.maxpv') for m in b['metricsList']))
        _,b=expand.request('price-fc',part,'non_financial','1991-01-01','2024-01-01')
        self.assertEqual((b['endDate'],b['adjustForwardDate']),('2024-01-01','2024-01-02'))
    def test_redaction(self):
        secret='unit-test-secret'
        raw=json.dumps(dict(error=dict(message='token='+secret,messages=[dict(message='invalid metrics')]))).encode()
        self.assertNotIn(secret,api.rejection_detail(raw,secret))
        self.assertIn('invalid metrics',api.rejection_detail(raw,secret))
    def test_audit_export(self):
        j=self.plan()
        self.center.action(dict(op='finish',id=j,confirm=True))
        path=recovery.export(self.center.dir)
        payload=json.loads((path/'处理记录.json').read_text('utf8'))
        self.assertEqual(payload['jobs'][0]['completed'],0)
        self.assertEqual(payload['jobs'][0]['closedGaps'],1)
        self.assertEqual(payload['missingBatches'][0]['code'],'601390')
        self.assertIn('实际成功',(path/'处理记录.md').read_text('utf8'))

if __name__=='__main__':unittest.main()
