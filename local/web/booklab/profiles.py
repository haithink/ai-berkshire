from supplement import *
def collect():
    todo=[('profile',c,i,t) for c,(i,t,n) in meta().items() if t and t>='2005' and i<t]
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        for _ in range(3):
            report=list(pool.map(fetch_profile,todo))
            log(len(todo),sum(x is True for x in report))
            todo=[item for item,x in zip(todo,report) if x is None]
            if not todo:break
            time.sleep(5)
def fetch_profile(job):
    _,c,i,t=job
    target=S/('names-'+c+'.json')
    if target.exists():return True
    if (S/('unknown-'+c+'.json')).exists():return False
    if not hasattr(local,'api'):local.api=api.Client()
    with lock,sqlite3.connect(P.parent/'index.sqlite3',timeout=15) as db:
        while True:
            db.execute('begin immediate')
            delay=pace.reserve(db,'profile')
            db.commit()
            if not delay:break
            time.sleep(delay+.01)
    try:
        rows=local.api('profile',{'stockCodes':[c]})['data']
        hist=[f.get('historyStockNames') for f in rows if f.get('stockCode')==c]
        if hist and hist[0]:
            target.write_text(json.dumps(hist[0],ensure_ascii=False),encoding='utf8')
            return True
        (S/('unknown-'+c+'.json')).write_text('[]')
    except api.Transient as e:
        with lock,sqlite3.connect(P.parent/'index.sqlite3') as db:pace.slow(db,pace.generation,getattr(e,'cooldown',None),'network',getattr(e,'retry_after',0))
        return None
    except api.Rejected:return False
    return False
if __name__=='__main__':collect()
