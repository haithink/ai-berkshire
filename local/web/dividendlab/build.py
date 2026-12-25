from engine import *
from lots import runlots
import zipfile, shutil
def verify():
    def load(n):return pd.read_csv(OUT/(n+'.csv'),dtype={'index':str,'code':str})
    nav,ledger,res,signals,ordr,lo=[load(k) for k in ['nav','ledger','results','signals','lot-orders','lots']]
    assert (ledger.signal<ledger.date).all() and (ordr.signal<ordr.date).all()
    assert (ledger.cash>=0).all() and (ledger.risk>=0).all() and (ordr.cash>=0).all()
    assert (ordr.delta%100==0).all()
    assert ((ledger.total-ledger.cash-ledger.risk).abs()<1e-5).all()
    assert ((ledger.netBuy.abs()*.0005-ledger.expense).abs()<1e-6).all()
    assert len(res)==110 and len(lo)==64
    for r in res.itertuples():
        h=nav[nav['case']==r.case]
        f=ledger[(ledger['case']==r.case)&(ledger.kind==r.kind)]
        assert abs(f.expense.sum()-r.fee)<1e-5 and f.deposit.sum()==r.capital
        assert np.allclose(h[h.day.isin(f.date)][r.kind],f.total,rtol=1e-10,atol=1e-6)
        assert len(f)==r.months and f.date.is_unique and h.day.is_unique
        assert abs(r.terminal-h[r.kind].iloc[-1])<1e-5
        fv=sum(row.deposit*(1+r.annual)**((pd.Timestamp(cut)-pd.Timestamp(row.date)).days/365) for row in f.itertuples())
        assert abs(r.terminal-fv)<.01
        if r.kind not in ('variable','dca'):
            sh=pd.Series([1e5,*h[r.kind].tolist()])
            assert abs(r.mdd-1+(sh/sh.cummax()).min())<1e-7
    # Annual spot checks from raw data, with future rows removed.
    for i in names:
        q=series('fundamental',i)[['pe_ttm.mcw','pb.mcw','dyr.mcw']].dropna()
        q.columns=['pe','pb','dy']
        ss=signals[(signals['index']==i)&(signals.lookback==5)]
        for row in ss.iloc[::12].itertuples():
            end=pd.Timestamp(row.end);win=q.loc[:end]
            assert abs(row.score-ranks(win,end,5)['score'])<1e-8
            if isinstance(row.exec,str):
                assert days[days.get_loc(end)+1]==pd.Timestamp(row.exec)
    print('Checked',len(nav),'days,',len(ledger),'ledger records,',len(ordr),'orders')
def generate():
    obj=json.loads((OUT/'study.json').read_text('utf8'))
    obj.update(lots=runlots(),labels={**labels,'matched':'等平均仓位'},names=list(names.items()))
    verify()
    tpl=(here/'report.html').read_text('utf-8-sig')
    js=(here/'view.js').read_text('utf-8-sig')
    def render(data):
        return tpl.replace('__LOGIC__',js).replace('__PAYLOAD__',json.dumps(data,ensure_ascii=False,allow_nan=False,default=lambda x:x.item()).replace('<','\\u003c'))
    shared=render(obj)
    (OUT/'research.html').write_text(shared,'utf8')
    if (here/'private.json').exists():
        p=json.loads((here/'private.json').read_text('utf8'))
        assert len(p['positions'])==3
        assert str(p['nav']) not in shared and all(str(t['cost_price'])+',' not in shared for t in p['positions'])
        (OUT/'personal.html').write_text(render(dict(obj,account=p)),'utf8')
    with zipfile.ZipFile(OUT/'study.zip','w',zipfile.ZIP_DEFLATED) as z:
        for n in ['data.py','engine.py','study.py','lots.py','report.html','view.js','build.py','README.md','fetch.py']:z.write(here/n,'source/'+n)
        for f in OUT.glob('*.csv'):z.write(f,'tables/'+f.name)
        z.write(OUT/'research.html','research.html')
    with zipfile.ZipFile(OUT/'study.zip') as z:
        assert not z.testzip() and all(b'"account":' not in z.read(k) for k in z.namelist() if k.endswith('.html'))
        print('zip entries',len(z.namelist()))
if __name__=='__main__':generate()
