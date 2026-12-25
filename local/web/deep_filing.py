"""Resolve CNINFO disclosure pages to public PDFs without following search-supplied hosts."""
import io
import json
import re
import subprocess
import sys
from datetime import date, timedelta
from http.client import HTTPException
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

STATIC='static.cninfo.com.cn'
MAX_BYTES=24*1024*1024
PDF_PATH=re.compile(r'/finalpage/([0-9]{4}-[0-9]{2}-[0-9]{2})/([0-9]{8,14})\.pdf',re.I)


def disclosure(url,code):
    """Return (id, date hint, dynamic page). Never use a supplied URL as a local request."""
    u=urlsplit(url)
    if u.scheme not in ('http','https'):return None
    if u.netloc.lower()==STATIC:
        m=PDF_PATH.fullmatch(u.path)
        if m:return m[2],m[1],False
    if u.netloc.lower() not in ('cninfo.com.cn','www.cninfo.com.cn') or u.path.rstrip('/')!='/new/disclosure/detail':
        return None
    q=parse_qs(u.query,keep_blank_values=True)
    if any(x.lower().startswith('hk') for x in q.get('plate',[])):return None
    ids=q.get('announcementId',[])
    if len(ids)!=1 or not re.fullmatch('[0-9]{8,14}',ids[0]) or q.get('stockCode',[code])!=[code]:
        return None
    hint=q.get('announcementTime',[''])[0]
    if re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}[ T]\d\d:\d\d(?::\d\d)?',hint):hint=hint[:10]
    return ids[0],hint,True


def candidates(url,p):
    info=disclosure(url,p['code'])
    if not info:return
    ident,hint,dynamic=info
    period=date.fromisoformat(p['period'])
    cutoff=date.fromisoformat(p['date'])
    days=[]
    if dynamic:
        m=re.search(r'最新可得定期报告 · '+re.escape(p['period'])+r' [^，\n]+，公告 ([0-9-]{10})',p['snapshot'])
        if m:days.append(m[1])
    if re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}',hint):
        days.append(hint)
        if dynamic:
            try:days.append(str(date.fromisoformat(hint)+timedelta(days=1)))
            except (ValueError,OverflowError):pass
    for day in dict.fromkeys(days):
        try:stamp=date.fromisoformat(day)
        except ValueError:continue
        if period<=stamp<=cutoff:
            yield day,f'https://{STATIC}/finalpage/{day}/{ident}.PDF'


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None


def _catalog(form=None,*,raise_network=False):
    """Read only the public A-share code list or the disclosure index, never a supplied host."""
    path='new/data/szse_stock.json' if form is None else 'new/hisAnnouncement/query'
    req=Request('https://www.cninfo.com.cn/'+path,
                data=None if form is None else urlencode(form).encode('ascii'),
                headers={'User-Agent':'Mozilla/5.0','Referer':'https://www.cninfo.com.cn/',
                         'Accept':'application/json','X-Requested-With':'XMLHttpRequest'})
    try:
        with build_opener(NoRedirect).open(req,timeout=7) as response:
            if response.status!=200:return {}
            data=response.read(4*1024*1024+1)
            if len(data)>4*1024*1024:return {}
            result=json.loads(data)
            return result if isinstance(result,dict) else {}
    except (OSError,HTTPException):
        if raise_network:raise
        return {}
    except ValueError:
        return {}


TYPES={'03':('yjdbg','第一季度报告'),'06':('bndbg','半年度报告'),
       '09':('sjdbg','第三季度报告'),'12':('ndbg','年度报告')}


def indexed_reports(p):
    """Resolve the exact mainland security and report period independently of search snippets."""
    code=p['code']
    if not re.fullmatch('(?:[036][0-9]{5}|920[0-9]{3})',code):return []
    period=date.fromisoformat(p['period'])
    start=period+timedelta(days=1)
    end=min(date.fromisoformat(p['date']),period+timedelta(days=180))
    if end<start:return []
    stocks=_catalog().get('stockList')
    if not isinstance(stocks,list):return []
    org=next((x.get('orgId') for x in stocks if isinstance(x,dict) and x.get('code')==code
              and x.get('category')=='A股'),None)
    if not isinstance(org,str) or not re.fullmatch('[a-zA-Z0-9]{5,32}',org):return []
    category,kind=TYPES[p['period'][5:7]]
    form=dict(pageNum=1,pageSize=30,column='sse' if code.startswith('6') else 'szse',
              tabName='fulltext',plate='',stock=code+','+org,searchkey='',secid='',
              category='category_'+category+'_szsh',trade='',seDate=f'{start}~{end}',
              sortName='',sortType='',isHLtitle='false')
    records=_catalog(form).get('announcements')
    if not isinstance(records,list):return []
    result=[]
    for item in records:
        if not isinstance(item,dict) or item.get('secCode')!=code or item.get('orgId')!=org:continue
        title=re.sub(r'\s+','',str(item.get('announcementTitle','')))
        recognized=kind.replace('第','第?') if period.month in (3,9) else kind
        if not re.search(str(period.year)+r'年'+recognized+r'(?:全文)?(?:[（(](?:更新|修订|更正)(?:版|稿)?[）)])?$',title):continue
        if re.search('摘要|境外|海外|H股|英文|取消|更正公告',title,re.I):continue
        path='/'+str(item.get('adjunctUrl','')).lstrip('/')
        m=PDF_PATH.fullmatch(path)
        if not m or m[2]!=str(item.get('announcementId')):continue
        try:day=date.fromisoformat(m[1])
        except ValueError:continue
        if start<=day<=end:
            result.append(dict(title=title[:160],date=m[1],url='https://'+STATIC+path,summary='巨潮资讯 A 股定期报告目录'))
    return sorted(result,key=lambda x:x['date'],reverse=True)[:3]


def download(url):
    u=urlsplit(url)
    if u.scheme!='https' or u.netloc!=STATIC or u.query or u.fragment or not PDF_PATH.fullmatch(u.path):
        return None
    try:
        with build_opener(NoRedirect).open(Request(url,headers={'User-Agent':'Mozilla/5.0'}),timeout=7) as r:
            if r.status!=200 or int(r.headers.get('Content-Length',0))>MAX_BYTES:return None
            data=r.read(MAX_BYTES+1)
            if len(data)<=MAX_BYTES and data.startswith(b'%PDF-'):return data
    except (OSError,ValueError,HTTPException):
        pass
    return None


def read_pdf(data):
    try:
        proc=subprocess.run([sys.executable,'-I','-B','-S',str(Path(__file__).resolve())],
                            input=data,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                            timeout=20,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if not proc.returncode:return proc.stdout.decode('utf-8')
    except (OSError,subprocess.TimeoutExpired,UnicodeError):
        pass
    return ''


if __name__=='__main__':
    sys.path.insert(0,str(Path(__file__).resolve().parent/'vendor'))
    from pypdf import PdfReader
    reader=PdfReader(io.BytesIO(sys.stdin.buffer.read(MAX_BYTES)))
    # Bounded extraction for long annual reports. Only selected excerpts enter the plan.
    for i,page in enumerate(reader.pages):
        if i>=80:break
        sys.stdout.buffer.write((page.extract_text()[:16000]+'\n').encode('utf-8','replace'))
