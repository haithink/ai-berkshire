import gzip, io, unittest
from unittest.mock import patch
import test_data_center as t
import lxr_filings as pdf

CODE='603556'
ORG='9900026786'
DAY='2026-10-31'
TITLE='杭州海兴电力科技股份有限公司2026年第三季度报告'
SOURCE='https://static.sse.com.cn/disclosure/listedinfo/announcement/c/new/2026-10-31/603556_A.pdf'
def row(id='1225649086',**fields):
    return dict(dict(secCode=CODE,orgId=ORG,announcementTitle=TITLE,announcementId=id,
                     adjunctUrl='finalpage/'+DAY+'/'+id+'.PDF'),**fields)
URL='https://static.cninfo.com.cn/'+row()['adjunctUrl']
PDF=b'%PDF-1.7\nexample\n%%EOF'
def stream(data):
    s=io.BytesIO(data)
    s.status=200
    s.headers={'Content-Length':str(len(data))}
    return s

class TestPDF(unittest.TestCase):
    def test_match(self):
        def match(rows):return pdf._match(rows,CODE,ORG,DAY,TITLE)
        for item in [row(announcementTitle=TITLE+'摘要'),row(secCode='601668'),row(orgId='wrong'),
                     row(announcementTitle=''),row(announcementId='1234567890'),
                     row(adjunctUrl='finalpage/2025-11-30/1225649086.PDF')]:
            with self.assertRaises(pdf.api.BatchIssue):match([item])
            self.assertEqual(match([item,row()]),(URL,))
        urls=match([row(),row('1225649087')])
        self.assertEqual(len(urls),2)
        with patch.object(pdf,'_ready',return_value=True),patch.object(pdf,'build_opener') as build:
            build.return_value.open.side_effect=[stream(PDF),stream(PDF),stream(PDF),stream(PDF+b' ')]
            self.assertEqual(pdf._download(self,urls,999),PDF)
            with self.assertRaises(pdf.api.BatchIssue):pdf._download(self,urls,999)
        with self.assertRaises(pdf.api.BatchIssue):
            pdf._match([row()],CODE,ORG,DAY,'经公司现任法定代表人签字和公司盖章的'+TITLE)
    def test_format(self):
        for data in [PDF,gzip.compress(PDF)]:
            self.assertEqual(pdf._read_pdf(stream(data),999),PDF)
            with self.assertRaises(t.Issue):pdf._read_pdf(stream(data),len(PDF)-1)
        for data in [b'<html>',gzip.compress(b'<html>'),PDF[:-5],gzip.compress(PDF)[:-4]]:
            with self.assertRaises(pdf.api.BatchIssue):pdf._read_pdf(stream(data),999)
        bad=stream(PDF)
        bad.headers['Content-Length']='100'
        with self.assertRaises(OSError):pdf._read_pdf(bad,999)
        with patch.object(pdf,'MAX_FILE',100):
            with self.assertRaises(pdf.api.BatchIssue):pdf._read_pdf(stream(gzip.compress(PDF*1000)),5000)
    def test_catalog_pages(self):
        with patch.object(pdf,'_ready',return_value=True),patch.object(pdf.deep_filing,'_catalog') as lookup:
            lookup.side_effect=[{'stockList':[dict(category='A股',code=CODE,orgId=ORG)]},
                                {'announcements':[row(announcementTitle=TITLE+'摘要')],'totalAnnouncement':2},
                                {'announcements':[row()],'totalAnnouncement':2}]
            self.assertEqual(pdf._cninfo_pdf(self,CODE,DAY,TITLE),(URL,))
            self.assertEqual(lookup.call_args.args[0]['pageNum'],2)
            self.assertEqual(lookup.call_args.args[0]['stock'],CODE+','+ORG)
    def test_stop(self):
        from threading import Event
        self.stop=Event()
        self.stop.set()
        with patch.object(pdf.deep_filing,'_catalog') as lookup:
            self.assertIsNone(pdf._cninfo_pdf(self,CODE,DAY,TITLE))
            lookup.assert_not_called()

class Recovery(unittest.TestCase):
    setUp=t.TestCenter.setUp
    cleanup=t.TestCenter.cleanup
    wait=t.TestCenter.wait
    def test_checkpoint(self):
        c=self.center
        c.status()
        with c.db() as db:
            db.execute('insert into pdf_queue(job,seq,code,day,title,url,filename) values(?,?,?,?,?,?,?)',
                       (1,0,CODE,DAY,TITLE,SOURCE,pdf.relative(CODE,SOURCE).as_posix()))
        def fetch():return pdf.fetch(c,dict(job=1,seq=0,code=CODE),t.dc.safe_path)
        with patch.object(pdf,'_ready',return_value=True),patch.object(pdf,'_cninfo_pdf',return_value=(URL,)),patch.object(pdf,'build_opener') as build:
            build.return_value.open.side_effect=[stream(gzip.compress(b'<html>denied')),stream(PDF)]
            with self.assertRaises(pdf.api.BatchIssue):fetch()
            with c.db() as db:
                self.assertEqual(tuple(db.execute('select url,bytes from pdf_queue').fetchone()),(SOURCE,0))
            self.assertEqual(fetch(),fetch())
            self.assertEqual(build.return_value.open.call_count,2)
            (c.dir/pdf.relative(CODE,URL)).write_bytes(PDF[:-5])
            with self.assertRaises(pdf.api.BatchIssue):fetch()

if __name__=='__main__':unittest.main()
