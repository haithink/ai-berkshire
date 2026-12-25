from engine import *
from risk import risk
from periods import periods
from batch import run_grid,rolling
import csv,zipfile,hashlib
from datetime import datetime

labels={'A1':'审计豁免＋市场过滤','A2':'取消审计限制','A3':'审计豁免 · 无择时','A4':'无审计限制 · 无择时（补充）','B1':'周线突破','B2':'周线突破＋8%止损','B3':'周线突破＋3倍 ATR','C1':'价值百强＋趋势','C2':'A1 与 B1 各半'}
def metric(a,b):
    x=pd.Series(a,dtype=float,index=b.index)
    m,y,n,dd=periods(x)
    r=x.iloc[-1]/x.iloc[0]-1
    br=b.iloc[-1]/b.iloc[0]-1
    ann=(1+r)**(252/(len(x)-1))-1
    assert abs(np.prod([1+v for v in m.values()])-1-r)<1e-7
    assert abs(np.prod([1+v for v in y.values()])-1-r)<1e-7
    return dict(total=r,annual=ann,mdd=dd,excess=r-br,months=m,years=y,recovery=n,calmar=ann/dd if dd else None,
        worst_month=min(m.values()),worst_year=min(y.values()),**risk(x.pct_change().iloc[1:],b.pct_change().iloc[1:]))
def summary(r,ref):
    s=metric(r['nav'],ref)
    tr=r['trades']
    pnl=[x[3] for x in r['closed']]
    win=[x for x in pnl if x>0];loss=[x for x in pnl if x<0]
    streak=worst=0
    for x in pnl:
        streak=streak+1 if x<0 else 0
        worst=max(streak,worst)
    s.update(streak=worst,trades=len(tr),fee=sum(sum(x[6:9]) for x in tr),
        turnover=sum(x[4]*x[5] for x in tr)*126/sum(r['nav'][1:]),duration=np.mean([x[5] for x in r['closed']]) if pnl else None,
        win=len(win)/len(pnl) if pnl else None,payoff=-np.mean(win)/np.mean(loss) if win and loss else None,
        exposure=1-np.mean(np.array(r['cash'])/r['nav']),stocks=np.mean(r['count']),first=tr[0][1] if tr else None)
    return s

def native(x):
    if isinstance(x,np.integer):return int(x)
    if isinstance(x,np.floating):return float(x)
    if isinstance(x,np.bool_):return bool(x)
    raise TypeError(type(x))
def dumps(x):
    return json.dumps(x,ensure_ascii=False,allow_nan=False,default=native,separators=(',',':'))
def export_csv(path,headers,rows):
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        wr=csv.writer(f)
        wr.writerow(headers.split())
        for row in rows:wr.writerow([("'"+x if isinstance(x,str) and x.startswith(('=','+','-','@')) else x) for x in row])
def generate(m,year=2013,cap=1000000,full=True):
    first=m.b.index[m.b.index<str(year)][-1]
    b=m.b.loc[first:'2026-12-18'].copy()
    dates=list(b.index)
    b.index=pd.to_datetime(b.index)
    ref=b['沪深300全收益']
    rid=datetime.now().strftime('%Y%m%d-%H%M%S')
    root=OUT/rid
    root.mkdir()
    res=dict(id=rid,labels=labels,dates=dates,cap=cap,tests={},bench={},names={},quality=[],extra=[],early=[],segments={})
    for n,x in b.items():
        if x.isna().any():raise ValueError('missing benchmark '+n)
        res['bench'][n]=dict(nav=(x/x.iloc[0]*cap).round(3).tolist(),stats=metric(x,ref))
    for t,q in m.q.items():
        if t>=first:res['quality'].append([t]+[q[k] for k in ('universe','obs','coverage','pb','unknown_mc','nohistory','st','low','missing','strict','wide','audit')])
    def record(k,mult,r):
        s=summary(r,ref)
        if mult==2:
            res['tests'][k]['stress']=s
            return
        r['stats']=s
        r['delisted']=sorted({row[2] for row in r['trades'] if m.u.info[row[2]][1]})
        assert max(r['count'])<=dict(A=30,B=10,C=15)[k[0]] or k=='C2' and max(r['count'])<=40
        assert all(row[0]<=row[1] for row in r['fails'])
        assert all(row[0]<row[1] for row in r['trades'])
        log(k,round(s['annual'],4),round(s['mdd'],4),s['trades'],s['first'])
        for c in r['pnl']:res['names'][c]=m.u.info[c][2]
        export_csv(root/(k+'-trades.csv'),'信号日 成交日 代码 方向 数量 成交价 佣金 印花税 滑点成本 原因 指标 策略',r['trades'])
        export_csv(root/(k+'-positions.csv'),'月末 代码 数量 市值 权重 行业 策略',r['snapshots'])
        export_csv(root/(k+'-nav.csv'),'日期 总权益 现金 证券与应收 持股数 基准权益',zip(dates,r['nav'],r['cash'],np.subtract(r['nav'],r['cash']),r['count'],res['bench']['沪深300全收益']['nav']))
        for field in ['nav','cash']:r[field]=[round(v,3) for v in r[field]]
        res['tests'][k]=r
    run_grid(labels,lambda k,mult:run(m,k,mult,first,dates[-1],cap),record,lambda *a:None)
    from validation import comparisons
    comparisons(res,m,first,dates[-1],cap,ref,b,root)
    for k,r in {**res['tests'],**res['bench']}.items():
        n=pd.Series(r['nav'],index=ref.index)
        res['segments'][k]=[]
        for a,z in [(2013,2019),(2020,2023),(2024,2026),(2019,2026),(2014,2015),(2018,2018),(2019,2021),(2022,2023)]:
            seg=n.loc[str(a):str(z)]
            res['segments'][k].append(None if a<year or seg.empty else seg.iloc[-1]/n.iloc[n.index.get_loc(seg.index[0])-1]-1)
    if full:
        idx=m.b.index
        start=idx[idx<'2005'][-1]
        early=m.b.loc[start:'2012-12-31'].iloc[:,0]
        early.index=pd.to_datetime(early.index)
        for k in ('B1','B2','B3'):
            rr=run(m,k,1,start,'2012-12-31',cap)
            res['early'].append([k,summary(rr,early),[e for e in rr['events'] if e[2]=='退市核销']])
        for k in (2,3,4):
            rr=run(m,'B3',1,first,dates[-1],cap,k)
            res['extra'].append([f'B3 · {k} × ATR',summary(rr,ref)])
        res['extra'].append(['B1 · 30周 / 2倍',res['tests']['B1']['stats']])
        d=connect()
        for length,volume in [(26,2),(35,2),(30,1.5),(30,2.5)]:
            en,out=signals(d,m.b,length,volume,True)
            m.en={k:sorted(v,key=lambda x:(-x[1],x[0])) for k,v in en.items()}
            m.sell.fill(np.nan)
            hits=out[out.sell]
            m.sell[hits.dt.map(m.w).to_numpy(),hits.code.map(m.j).to_numpy()]=1
            del out
            rr=run(m,'B1',1,first,dates[-1],cap)
            res['extra'].append([f'B1 · {length}周 / {volume}倍',summary(rr,ref)])
        d.close()
    export_csv(root/'coverage.csv','日期 上市数 当日估值数 市值覆盖 市场PB 市值无记录 缺历史名称 识别ST 低PB 十年利润不全 豁免池 放宽池 审计待核',res['quality'])
    export_csv(root/'summary.csv','策略 年化收益 累计收益 最大回撤 夏普 胜率 年换手 交易次数 成本翻倍年化',[[k]+[r['stats'][f] for f in ['annual','total','mdd','sharpe','win','turnover','trades']]+[r['stress']['annual']] for k,r in res['tests'].items()])
    with zipfile.ZipFile(root/'source.zip','w',zipfile.ZIP_DEFLATED) as z:
        for f in HERE.iterdir():
            if f.suffix in ('.py','.html','.js','.md'):z.write(f,f.name)
    (root/'results.json').write_text(dumps(res),encoding='utf8')
    log('saved',rid)
    return root
