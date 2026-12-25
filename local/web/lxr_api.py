"""Lixinger personal-use A-share API. No network activity on import, plan or local query."""
import gzip
import io
import json
import os
import re
from datetime import date, datetime, timedelta, timezone
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, build_opener, HTTPRedirectHandler
from research import Issue

DATASETS={
 'company':'基础信息','profile':'公司概况','equity-change':'股本变动','candlestick':'日 K 线（不复权）',
 'volatility':'波动率（20 日）','shareholders-num':'股东人数','senior-executive-shares-change':'高管增减持',
 'major-shareholders-shares-change':'大股东增减持','trading-abnormal':'龙虎榜','block-deal':'大宗交易',
 'pledge':'股权质押','operation-revenue-constitution':'营收构成','operating-data':'经营数据',
 'indices':'所属指数','industries':'所属行业','announcement':'公告目录','shareholders-interaction':'互动易',
 'measures':'监管措施','inquiry':'问询函','majority-shareholders':'前十大股东',
 'nolimit-shareholders':'前十大流通股东','fund-shareholders':'公募基金持股','fund-collection-shareholders':'基金公司持股',
 'dividend':'分红','allotment':'配股','customers':'客户','suppliers':'供应商','fundamental':'基本面估值 · 非金融',
 'fs':'财务报表 · 非金融','hot':'热度 · 分红再投入收益率','mutual-market':'互联互通',
 'margin-trading-and-securities-lending':'融资融券'}
ENDPOINTS={'company':'','fs':'/fs/non_financial','fundamental':'/fundamental/non_financial','hot':'/hot/tr_dri'}
for _group in ('fs','fundamental'):
    for _form in ('non_financial','bank','insurance','security','other_financial'):
        ENDPOINTS[_group+'/'+_form]='/'+_group+'/'+_form
INDEX_ROUTES={'index','index/constituents','index/constituent-weightings','index/candlestick',
 'index/drawdown','index/volatility','index/tracking-fund','index/fundamental','index/hot/cp',
 'index/mutual-market','index/margin-trading-and-securities-lending'}
INDEX_ROUTES.update('index/fs/'+f for f in ('hybrid','non_financial','bank','insurance','security','other_financial','reit'))
SNAPSHOTS={'profile','hot','indices','industries'}
FINANCE={'fs','fundamental'}
METRICS={
 'fs':['q.'+x+'.t' for x in (
   'bs.ta bs.tca bs.cabb bs.ar bs.i bs.ca bs.gw bs.tl bs.tcl bs.stl bs.ltl bs.toe bs.tetoshopc '
   'ps.toi ps.oi ps.oc ps.op ps.np ps.npatshaoehopc ps.npatoshopc ps.npadnrpatoshaopc ps.beps ps.deps '
   'cfs.crfscapls cfs.ncffoa cfs.ncffia cfs.ncfffa cfs.cpfpfiaolta m.roe m.roa m.gp_m m.tl_ta_r').split()],
 'fundamental':('pe_ttm d_pe_ttm pb pb_wo_gw ps_ttm dyr pcf_ttm ev_ebit_r ev_ebitda_r ey sp spc spa tv ta to_r '
                'shn mc mc_om cmc ecmc ecmc_psh').split()+[f'{i}.{y}.cvpos' for i in ('pe_ttm','pb','dyr') for y in ('y3','y5','y10','fs')]}
TOKEN=Path(os.environ.get('LOCALAPPDATA',''))/'AI-Berkshire'/'lixinger.dpapi'
CODE=re.compile(r'[0-9]{6}')
CHINA=timezone(timedelta(hours=8))
def today():return datetime.now(CHINA).date()
def now():return datetime.now(CHINA).isoformat(timespec='seconds')
def iso(v):
    try:
        if not isinstance(v,str) or not re.fullmatch(r'\d{4}-\d\d-\d\d',v):raise ValueError
        return date.fromisoformat(v)
    except ValueError:raise Issue('请检查起止日期。') from None

def data_day(value):
    if not isinstance(value,str):raise Issue('响应缺少日期。')
    try:
        dt=datetime.fromisoformat(value)
        return str((dt.astimezone(CHINA) if dt.tzinfo else dt).date())
    except ValueError:raise Issue('接口日期格式异常。') from None

def payload(kind,code,start,end,page=0):
    if kind not in DATASETS:raise Issue('未知数据类型。')
    if kind=='company':return dict(pageIndex=page,includeDelisted=False)
    if not CODE.fullmatch(code):raise Issue('证券代码需为 6 位数字。')
    if kind in ('profile','hot'):return dict(stockCodes=[code])
    if kind in ('indices','industries'):return dict(stockCode=code,date=end)
    params=dict(startDate=start,endDate=end)
    if kind in METRICS:params.update(stockCodes=[code],metricsList=METRICS[kind])
    else:params['stockCode']=code
    if kind=='candlestick':params['type']='ex_rights'
    if kind=='volatility':params['volatilityDays']=20
    return params

class BatchIssue(Issue):
    """Invalid data confined to a single code and time window."""

def records(kind,code,rows,lo,hi,overflow=None):
    normalized=[]
    for row in rows:
        if not isinstance(row,dict):raise Issue('数据行格式异常。')
        if kind not in ('indices','industries') and row.get('stockCode',code)!=code:
            raise Issue('响应证券代码与请求不匹配。')
        if kind in SNAPSHOTS:day=hi
        else:day=data_day(row.get('date') or row.get('declarationDate'))
        if not lo<=day<=hi:
            if overflow is None:raise Issue('返回日期超出请求区间，未写入。')
            overflow.append((day,row))
            continue
        normalized.append(dict(day=day,body=json.dumps(row,ensure_ascii=False,allow_nan=False,separators=(',',':'))))
    return normalized

class Transient(Issue):
    def __init__(self,message,retry_after=0):
        super().__init__(message)
        self.retry_after=retry_after
class Denied(Issue):pass
class Rejected(Denied):pass
class Throttled(Transient):
    def __init__(self,header=None):
        from email.utils import parsedate_to_datetime
        self.cooldown=60
        if header:
            try:
                seconds=int(header) if header.isdecimal() else int((parsedate_to_datetime(header)-datetime.now(timezone.utc)).total_seconds())+1
                self.cooldown=max(self.cooldown,seconds)
            except (TypeError,ValueError,OverflowError):pass
        super().__init__('理杏仁限流（429），已停止当前任务，稍后再继续。')
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def rejection_detail(raw,token):
    """Only retain validation messages, with credentials removed before persistence."""
    try:
        if raw.startswith(b'\x1f\x8b'):
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f:raw=f.read(16385)
        if len(raw)>16384:return ''
        data=json.loads(raw)
        error=data.get('error',{})
        messages=[error.get('message','')]+[
            x.get('message','') for x in error.get('messages',[]) if isinstance(x,dict)]
        detail=' '.join(m for m in messages if isinstance(m,str))
        return re.sub(r'[\x00-\x1f\x7f]',' ',detail.replace(token,'[已隐藏密钥]'))[:800]
    except (AttributeError,TypeError,ValueError,OSError,EOFError):return ''

def load_token():
    import ctypes as c
    class Blob(c.Structure):
        _fields_=[('size',c.c_uint32),('data',c.c_void_p)]
    if not TOKEN.is_file():raise Denied('需先在本机配置理杏仁 Token。')
    encrypted=c.create_string_buffer(TOKEN.read_bytes())
    src=Blob(len(encrypted)-1,c.addressof(encrypted))
    out=Blob()
    if not c.windll.crypt32.CryptUnprotectData(c.byref(src),None,None,None,None,1,c.byref(out)):
        raise Denied('无法解密 Token，请用当前 Windows 用户重新配置。')
    try:
        raw=c.string_at(out.data,out.size)
        if not re.fullmatch(rb'[\x21-\x7e]{8,512}',raw):raise Denied('Token 格式异常。')
        return raw.decode('ascii')
    finally:
        c.memset(out.data,0,out.size)
        c.windll.kernel32.LocalFree(c.c_void_p(out.data))

class Client:
    def __init__(self):
        self.token=load_token()
        self.opener=build_opener(NoRedirect)
    def __call__(self,kind,params):
        if kind not in DATASETS and kind not in ENDPOINTS and kind not in INDEX_ROUTES:raise Issue('不支持的接口。')
        url=('https://open.lixinger.com/api/cn/'+kind if kind in INDEX_ROUTES else
             'https://open.lixinger.com/api/cn/company'+ENDPOINTS.get(kind,'/'+kind))
        req=Request(url,json.dumps(dict(params,token=self.token)).encode(),
                    headers={'Content-Type':'application/json','Accept-Encoding':'gzip','Accept':'application/json'})
        cap=48*1024**2
        try:
            with self.opener.open(req,timeout=35) as r:
                raw=r.read(cap+1)
                if len(raw)>cap:raise BatchIssue('单批数据过大，请缩短日期范围。')
                if r.headers.get('Content-Encoding','').lower()=='gzip':
                    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as gz:raw=gz.read(cap+1)
                if len(raw)>cap:raise BatchIssue('单批数据过大，请缩短日期范围。')
                if self.token.encode() in raw:raise Denied('接口异常回显认证信息，已停止。')
                data=json.loads(raw)
        except HTTPError as e:
            if e.code==429:raise Throttled(e.headers.get('Retry-After')) from None
            if e.code==408 or 500<=e.code<=599:
                header=e.headers.get('Retry-After')
                raise Transient(f'接口繁忙（HTTP {e.code}）',Throttled(header).cooldown if header else 0) from None
            failure=Rejected if e.code in (400,403,422) else Denied
            detail=rejection_detail(e.read(16385),self.token) if e.code in (400,403,422) else ''
            raise failure(f'接口拒绝请求（HTTP {e.code}），'+(detail or '请核对权限与参数。')) from None
        except (OSError,HTTPException,EOFError,ValueError) as exc:
            # Report only exception classes, never URLs, headers or response bodies.
            cause=getattr(exc,'reason',exc)
            category='响应格式异常' if isinstance(exc,ValueError) else '网络连接异常'
            raise Transient(f'{category}（{type(cause).__name__}）') from None
        if isinstance(data,dict) and str(data.get('code'))=='429':raise Throttled()
        if isinstance(data,dict) and str(data.get('code')) in ('400','403','422'):
            raise Rejected('当前接口拒绝访问，请核对套餐与参数。')
        if not isinstance(data,dict) or data.get('code')!=1:raise Denied('接口未返回成功状态，请检查 Token、套餐和参数。')
        if not isinstance(data.get('data'),list):raise Issue('接口返回结构不符。')
        return data
