"""One-off authorized data repair, separate from the offline engine."""
from common import *
import threading,concurrent.futures
sys.path.insert(0,str(HERE.parent))
import lxr_api as api
from lxr_rate import Pace
S=OUT/'supplement'
S.mkdir(exist_ok=True)
lock=threading.Lock()
pace=Pace()
local=threading.local()
stop=threading.Event()
def fetch(args):
    kind,c,start,end=args
    target=S/f'{kind}-{c}-{start}-{end}.json'
    if target.exists():return True
    params=api.payload(kind,c,start,end)
    if kind=='fundamental':params.update(metricsList=['mc','pb','pe_ttm'])
    if not hasattr(local,'api'):local.api=api.Client()
    for attempt in range(3):
        if stop.is_set():return False
        while True:
            with lock,sqlite3.connect(P.parent/'index.sqlite3',timeout=15) as db:
                db.execute('begin immediate')
                wait=pace.reserve(db,kind)
            if not wait:break
            if wait>120:stop.set();return False
            time.sleep(wait+.02)
        try:
            rows=local.api(kind,params)['data']
            if not all(isinstance(x,dict) and x.get('stockCode',c)==c and x.get('date') for x in rows):raise ValueError(c)
            tmp=target.with_suffix('.tmp')
            tmp.write_text(json.dumps(rows,ensure_ascii=False),encoding='utf8')
            tmp.replace(target)
            return True
        except api.Rejected as e:
            log('rejected',args,str(e)[:80]);return False
        except api.Transient as e:
            with lock,sqlite3.connect(P.parent/'index.sqlite3',timeout=15) as db:
                pace.slow(db,pace.generation,getattr(e,'cooldown',None),'network',getattr(e,'retry_after',0))
            time.sleep(3*2**attempt)
        except api.Issue:
            stop.set()
            log('stopped',c)
            return False
    return False
def main():
    jobs=[('fundamental','000022','2011-01-01','2018-12-25'),('candlestick','000022','2011-01-01','2018-12-25')]
    for c,(ipo,t,n) in meta().items():
        if not t or t<'2005' or ipo>=t:continue
        for y in (2001,2011,2021):
            lo=max(ipo,f'{y}-01-01')
            hi=min(t,f'{y+9}-12-31')
            if lo<=hi:jobs.append(('dividend',c,lo,hi))
    log(len(jobs),'batches')
    with concurrent.futures.ThreadPoolExecutor(5) as pool:
        for i,ok in enumerate(pool.map(fetch,jobs)):
            if i%100==0:log(i,ok)
    log('files',len(list(S.glob('*.json'))))
if __name__=='__main__':main()
