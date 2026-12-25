"""Persisted daily raw/forward-adjusted bars. Public fallback. Network <=2 requests/sec."""
from pathlib import Path
from datetime import date
from urllib.request import Request,urlopen
import json,threading,time,math
import duckdb

BASE=Path('D:/InvestmentData/Lixinger/Parquet')
class Feed:
    def __init__(self):self.last=0.;self.pace=threading.Lock()
    def get(self,url):
        with self.pace:
            time.sleep(max(0,.5-(time.monotonic()-self.last)))
            self.last=time.monotonic()
        req=Request(url,headers={'User-Agent':'Mozilla/5.0','Referer':'https://gu.qq.com/'})
        with urlopen(req,timeout=10) as r:
            if r.status!=200:raise ValueError('行情请求失败')
            return json.loads(r.read(4_000_000).decode('utf8'))
    def remote(self,symbol,adjusted=False):
        endpoint='fqkline/get' if adjusted else 'kline/kline'
        param=symbol+',day,,,640'+(',qfq' if adjusted else '')
        obj=self.get('https://web.ifzq.gtimg.cn/appstock/app/'+endpoint+'?param='+param)
        if obj.get('code')!=0:raise ValueError('行情源拒绝')
        payload=obj['data'][symbol]
        bars=payload.get('qfqday',payload.get('day')) if adjusted else payload.get('day')
        if not isinstance(bars,list) or not bars:raise ValueError('日线为空')
        out={}
        for row in bars:
            dt=row[0];date.fromisoformat(dt)
            op,cl,hi,lo,vol=map(float,row[1:6])
            if (not all(math.isfinite(v) for v in (op,cl,hi,lo,vol)) or min(op,cl,hi,lo)<=0
                or vol<0 or max(op,cl)>hi+1e-7 or min(op,cl)<lo-1e-7 or dt in out):raise ValueError('无效日线')
            out[dt]=dict(open=op,close=cl,high=hi,low=lo,volume=vol)
        return out
    def calendar(self,end):
        return [day for day in sorted(self.remote('sh000001')) if day<=end]
    def local(self,code):
        a=BASE/'candlestick'/(code+'.parquet');b=BASE/'price-fc'/(code+'.parquet')
        if not a.is_file() or not b.is_file():return {},{}
        with duckdb.connect(config={'threads':1,'memory_limit':'256MB'}) as db:
            def scan(f):
                rows=db.execute('select body from read_parquet(?) order by day desc limit 680',[str(f)]).fetchall()
                out={}
                for text, in rows:
                    x=json.loads(text)
                    if all(isinstance(x.get(k),(float,int)) and x[k]>0 for k in ['open','close','high','low']):
                        out[x['date'][:10]]={k:float(x.get(k) or 0) for k in ['open','close','high','low','volume']}
                return out
            return scan(a),scan(b)
    def bars(self,code,exchange,kind,start,end):
        raw,adj=self.local(code) if kind=='stock' else ({},{})
        local_ok=raw and adj and max(raw)>=end and max(adj)>=end
        src='理杏仁本地'
        if not local_ok:
            raw=self.remote(exchange+code)
            adj=self.remote(exchange+code,True)
            src='腾讯公开日线'
            # Tencent appends a 2-decimal intraday quote to its 3-decimal series.
            # Forward-adjusted most-recent point has factor 1. Preserve raw quote precision.
            latest=max(adj)
            if latest in raw and latest==max(raw):
                if all(abs(adj[latest][k]-raw[latest][k])<=.0051 for k in ['open','close']):
                    adj[latest]=raw[latest].copy()
                else:raise ValueError('最新复权锚点与原价不一致')
        if not (raw and adj):raise ValueError('复权或原始日线缺失')
        out=[]
        for dt in sorted(set(raw)&set(adj)):
            if not start<=dt<=end:continue
            r=raw[dt];a=adj[dt]
            if r['volume']<=0:continue
            if not all(a[k]>0 and math.isfinite(a[k]) for k in ('open','close')):raise ValueError('无效复权价')
            out.append(dict(day=dt,**r,aopen=a['open'],aclose=a['close'],source=src))
        if not out:raise ValueError('观察期尚无有效日线')
        return out
