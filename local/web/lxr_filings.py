"""Local archive of selected public disclosures. Never use the Lixinger client for PDFs."""
import hashlib
import gzip
import io
import zlib
import deep_filing
import json
import os
import re
import time
from urllib.parse import urlsplit
from urllib.request import Request,build_opener
from urllib.error import HTTPError
from http.client import HTTPException
from pathlib import Path
import lxr_api as api
from research import Issue

KIND='archive-pdf'
LIMIT=10_000_000_000
MAX_FILE=128*1024*1024
SCHEMA="""
create table if not exists pdf_queue(job integer,seq integer,code text,day text,title text,url text,
    filename text unique,bytes integer default 0,sha text,primary key(job,seq));
"""
HOSTS={'static.sse.com.cn':r'/disclosure/listedinfo/announcement/[A-Za-z0-9_/-]+\.pdf',
       'disc.static.szse.cn':r'/disc/disk\d+/finalpage/[\d-]+/[A-Za-z0-9_-]+\.pdf',
       'static.cninfo.com.cn':r'/finalpage/[\d-]+/\d+\.pdf'}

def _norm_title(value):
    return re.sub(r'\s+','',value).replace('：',':') if isinstance(value,str) else ''

def _ready(c):
    if c.stop.wait(max(0,getattr(c,'pdf_time',0)-time.monotonic())):return False
    c.check()
    c.pdf_time=time.monotonic()+1.5
    return True

def _match(records,code,org,day,title):
    target=_norm_title(title)
    candidates=set()
    for row in records:
        if not isinstance(row,dict) or row.get('secCode')!=code or row.get('orgId')!=org:continue
        row_title=_norm_title(row.get('announcementTitle'))
        if not target or row_title!=target:continue
        path='/'+str(row.get('adjunctUrl','')).lstrip('/')
        m=deep_filing.PDF_PATH.fullmatch(path)
        if m and m[1]==day and m[2]==str(row.get('announcementId')):
            candidates.add('https://static.cninfo.com.cn'+path)
    if not candidates:
        if '签字' in target and '盖章' in target:
            raise api.BatchIssue('巨潮目录缺少独立签章版，普通正文不能替代。')
        raise api.BatchIssue('巨潮目录未匹配公告代码、日期、标题及编号。')
    if len(candidates)>3:raise api.BatchIssue('巨潮目录同名公告过多，无法确认原件。')
    return tuple(sorted(candidates))

def _cninfo_pdf(c,code,day,title):
    # Use the mainland issuer ID, including for dual-listed companies.
    org=getattr(c,'pdf_orgs',{}).get(code)
    if not org:
        if not _ready(c):return None
        stocks=deep_filing._catalog(raise_network=True).get('stockList')
        if not isinstance(stocks,list) or not stocks:raise OSError('巨潮证券目录暂不可用。')
        c.pdf_orgs={x.get('code'):x['orgId'] for x in stocks if isinstance(x,dict)
                    and x.get('category')=='A股' and isinstance(x.get('code'),str)
                    and isinstance(x.get('orgId'),str) and re.fullmatch('[a-zA-Z0-9]{5,32}',x['orgId'])}
        org=c.pdf_orgs.get(code)
        if not org:raise api.BatchIssue('巨潮目录未找到该 A 股。')
    form=dict(pageNum=1,pageSize=30,column='sse',tabName='fulltext',plate='',stock=code+','+org,
              searchkey='',secid='',category='',trade='',seDate=day+'~'+day,
              sortName='',sortType='',isHLtitle='false')
    records=[]
    for page in range(1,6):
        if not _ready(c):return None
        result=deep_filing._catalog(dict(form,pageNum=page),raise_network=True)
        rows=result.get('announcements')
        if not isinstance(rows,list):raise OSError('巨潮公告目录暂不可用。')
        records.extend(rows)
        if not result.get('hasMore') and len(records)>=result.get('totalAnnouncement',0):
            return _match(records,code,org,day,title)
    raise api.BatchIssue('当日公告目录未读完整，无法唯一匹配。')

def _read_pdf(stream,budget):
    if stream.status!=200:raise api.BatchIssue('公告原文响应不完整。')
    length=stream.headers.get('Content-Length')
    if length is not None:
        if not str(length).isdecimal():raise api.BatchIssue('公告长度异常。')
        if int(length)>MAX_FILE:raise api.BatchIssue('公告文件超过 128 MiB。')
    raw=stream.read(MAX_FILE+1)
    if len(raw)>MAX_FILE:raise api.BatchIssue('公告文件超过 128 MiB。')
    if length is not None and len(raw)!=int(length):raise OSError('公告原文响应不完整。')
    if raw.startswith(b'\x1f\x8b'):
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f:raw=f.read(min(MAX_FILE,budget)+1)
        except (OSError,EOFError,zlib.error):
            raise api.BatchIssue('公告压缩内容损坏。') from None
    _validate(raw[:5],raw[-4096:],len(raw),budget)
    return raw

def _validate(head,tail,size,budget):
    if size>MAX_FILE:raise api.BatchIssue('公告文件超过 128 MiB。')
    if size>budget:raise Issue('PDF 达到 10 GB 总额上限。')
    if head!=b'%PDF-':raise api.BatchIssue('公告站点未返回 PDF 原文。')
    if b'%%EOF' not in tail:raise api.BatchIssue('PDF 缺少结束标志。')
def official(raw):
    u=urlsplit(raw)
    if u.scheme not in ('http','https') or u.netloc not in HOSTS or u.query or u.fragment:return ''
    if not re.fullmatch(HOSTS[u.netloc],u.path,re.I):return ''
    return 'https://'+u.netloc+u.path

def relative(code,url):
    if not api.CODE.fullmatch(code) or not official(url):raise Issue('公告路径异常。')
    return Path('Filings')/code/(hashlib.sha256(url.encode()).hexdigest()+'.pdf')

def plan(c,db,codes,lo,hi):
    picks={}
    for code in sorted(set(codes)):
        file=c.file('announcement',code)
        if not file.is_file() or file.is_symlink():raise Issue('公告目录尚未就绪。')
        for day,body in c.sql().execute("select day,body from read_parquet(?) where day between ? and ?",
                [str(file),lo,hi]).fetchall():
            r=json.loads(body)
            title=r.get('linkText','')
            report=bool({'fs_full','fs_full_m'} & set(r.get('types') or []))
            if not report and not re.search('重大资产|重大合同|重大诉讼|重大仲裁|重大事项|立案|行政处罚|业绩预告|权益分派实施|回购股份方案|重大投资|减值准备|退市风险提示',title):continue
            if re.search('摘要|英文版|取消公告',title):continue
            url=official(r.get('linkUrl',''))
            if url:picks[url]=(report,day,code,title)
    if not picks:raise Issue('无可用的官方 PDF 链接。')
    job=db.execute("""insert into jobs(kind,created,state,mode,lo,hi,total) values(?,?,'queued','expansion',?,?,?)""",
                   (KIND,api.now(),lo,hi,len(picks))).lastrowid
    db.execute('insert into expansion_jobs values(?,?)',(job,KIND))
    for seq,(url,(_,day,code,title)) in enumerate(sorted(picks.items(),key=lambda x:x[1],reverse=True)):
        db.execute('insert into parts(job,seq,code,lo,hi) values(?,?,?,?,?)',(job,seq,code,day,day))
        db.execute('insert into pdf_queue(job,seq,code,day,title,url,filename) values(?,?,?,?,?,?,?)',
                   (job,seq,code,day,title,url,relative(code,url).as_posix()))
    return job

def _download(c,urls,budget):
    # Different IDs can identify identical files. Never rank versions by ID.
    digest=None
    for url in urls:
        if not _ready(c):return None
        req=Request(url,headers={'User-Agent':'Mozilla/5.0','Accept':'application/pdf'})
        with build_opener(api.NoRedirect).open(req,timeout=35) as stream:
            data=_read_pdf(stream,budget)
        if len(urls)>1:
            current=hashlib.sha256(data).digest()
            if digest is not None and current!=digest:
                raise api.BatchIssue('同日同名公告内容不同，无法确认原件。')
            digest=current
    return data

def fetch(c,part,safe):
    with c.db() as db:
        item=db.execute('select * from pdf_queue where job=? and seq=?',(part['job'],part['seq'])).fetchone()
        budget=LIMIT-db.execute('select coalesce(sum(bytes),0) from pdf_queue').fetchone()[0]
    code,url=item['code'],item['url']
    path=relative(code,url)
    if path.as_posix()!=item['filename'] or code!=part['code'] or url!=official(url):raise Issue('公告地址校验未通过。')
    folder=safe(safe(c.dir/'Filings')/code)
    dest=folder/path.name
    if dest.is_symlink():raise Issue('PDF 文件路径异常。')
    if budget<=0:raise Issue('PDF 达到 10 GB 总额上限。')
    urls=(url,)
    for attempt in range(3):
        try:
            if dest.is_file():break
            if urlsplit(url).netloc=='static.sse.com.cn':
                # SSE static links may return an HTML denial page with status 200.
                urls=_cninfo_pdf(c,code,item['day'],item['title'])
                if not urls:return None
                url=urls[-1]
                dest=folder/relative(code,url).name
                if dest.is_symlink():raise Issue('PDF 文件路径异常。')
                if dest.is_file():break
            data=_download(c,urls,budget)
            if data is None:return None
        except HTTPError as e:
            if e.code in (401,403):raise Issue('公告网站拒绝访问，已停止归档。') from None
            if e.code==429:c.pdf_time=time.monotonic()+max(120,api.Throttled(e.headers.get('Retry-After')).cooldown)
            elif e.code<500:raise api.BatchIssue('公告链接不可用。') from None
            else:c.pdf_time=time.monotonic()+10*(attempt+1)
        except (OSError,HTTPException):
            c.pdf_time=time.monotonic()+10*(attempt+1)
        else:
            temp=dest.with_suffix('.pending')
            if temp.is_symlink():raise Issue('PDF 临时路径异常。')
            try:
                temp.write_bytes(data)
                os.replace(temp,dest)
            finally:
                if temp.is_file():temp.unlink()
            break
    else:raise api.BatchIssue('公告目录或原文下载暂时失败。')
    size=dest.stat().st_size
    with dest.open('rb') as f:
        head=f.read(5)
        f.seek(max(0,size-4096))
        _validate(head,f.read(4096),size,budget)
        f.seek(0)
        sha=hashlib.file_digest(f,'sha256').hexdigest()
    return dict(data=[dict(size=size,sha=sha,url=url)])

def query(c,db,code,lo,hi,offset):
    hits=db.execute("""select code,day,title,url,filename,bytes,sha from pdf_queue
        where bytes>0 and code=? and day between ? and ? order by day desc limit 31 offset ?""",
        (code,lo,hi,offset)).fetchall()
    return dict(rows=[dict(code=code,day=x['day'],data=dict(name=x['title'],link=x['url'],
        path=str(c.dir/x['filename']),bytes=x['bytes'],sha256=x['sha'])) for x in hits[:30]],more=len(hits)>30)
