"""Frozen data, all local. No calls to the portfolio service or external sites."""
from pathlib import Path
import sys, re, json,os
here=Path(__file__).resolve().parent
sys.path.insert(0,os.environ.get('BOOKLAB',str(here.parent/'booklab')))
from common import connect,P,np,pd
CACHE=Path(os.environ.get('ETF_DATA',str(here/'cache')))
OUT=Path(os.environ.get('ETF_OUT',str(here/'output')))
OUT.mkdir(parents=True,exist_ok=True)
names={'000922':'中证红利','000015':'上证红利','987016':'国证港股通红利低波','930914':'中证港股通高股息','H30269':'中证红利低波','930955':'红利低波100'}
mapping={'510880':'000015','515180':'000922','159569':'987016','513830':'930914'}
short={'510880':'华泰柏瑞','515180':'易方达','159569':'景顺长城','513830':'嘉实'}
cut='2026-12-23'
d=connect()
def idxfile(k,c):return "'"+(P/'index'/k/(c+'.parquet')).as_posix()+"'"
def ys(k,c,ext=''):
    return [json.loads(row[0]) for row in d.execute(f"select body from {idxfile(k,c)} {ext}").fetchall()]
def series(k,c):
    z=pd.DataFrame(ys(k,c,f"where day<='{cut}' order by day"))
    z.index=pd.to_datetime(z.date.str[:10]);assert z.index.is_unique
    return z
def raw(c,s):return (CACHE/(c+s)).read_text('utf8')
def csv(df,name):
    pd.DataFrame(df).to_csv(OUT/(name+'.csv'),index=False,encoding='utf-8-sig',float_format='%.9f')
def fund(c):
    s=raw(c,'nav')
    assert re.search(r'fS_code\s*=\s*"'+c+'"',s)
    t=pd.DataFrame(json.loads(re.search(r'Data_netWorthTrend\s*=\s*(\[.*?\]);',s)[1]))
    t.index=pd.to_datetime(t.x,unit='ms',utc=True).dt.tz_convert('Asia/Shanghai').dt.tz_localize(None).dt.normalize()
    ss=' '.join(re.sub('<[^>]+>',' ',raw(c,'div')).split())
    di={pd.Timestamp(dt):float(v)/10 for dt,v in re.findall('(20..-..-..) 每10份派现金([0-9.]+)元',ss)}
    assert len(di)=={'510880':19,'515180':7,'159569':4,'513830':0}[c]
    t['dist']=[di.get(x,0) for x in t.index]
    m=pd.DataFrame(json.loads(raw(c,'daily')));m.index=pd.to_datetime(m.day)
    m=m.loc[:cut,['close','volume']].astype(float)
    assert m.index.is_unique and m.index.is_monotonic_increasing
    assert t.index.is_unique and t.index.is_monotonic_increasing
    assert days[days>=m.index[0]].equals(m.index) and m.index.isin(t.index).all()
    t=t.loc[m.index[0]:cut]
    assert ((t.y+t.dist)/t.y.shift()-1-t.equityReturn/100).abs().iloc[1:].max()<0.000051
    t=t.loc[m.index]
    assert all(dt in t.index for dt in di if m.index[0]<=dt<=m.index[-1])
    # Net value changes and exchange-traded returns including distributions
    m['nav']=t.y
    m['dist']=t.dist
    for price,key in [('nav','nav_tr'),('close','market_tr')]:
        g=(m[price]+m.dist)/m[price].shift()

        assert g.iloc[1:].between(.85,1.15).all()
        m[key]=g.fillna(1).cumprod()
    return m
days=series('price','000922').index
def base():
    levels={};rawval={};weights={};funddata={};details=[]
    for i in names:
        q=series('fundamental',i)[['pe_ttm.mcw','pb.mcw','dyr.mcw']].dropna()
        q.columns=['pe','pb','dy']
        assert q.gt(0).all().all()
        rawval[i]=q
        if i in ['000922','000015','H30269','930955']:
            t=series('total-return',i).close
            assert t.index.equals(days[days>=t.index[0]])
            assert t.pct_change().dropna().abs().max()<.146
            levels[i]=t
        if i in mapping.values():
            records=ys('weightings',i,"where day='2026-11-30'")
            ww={x['stockCode']:x['weighting'] for x in records}
            assert abs(sum(ww.values())-1)<.001 and len(ww)==len(records)
            weights[i]=pd.Series(ww)/sum(ww.values())
    for c,i in mapping.items():
        m=fund(c)
        funddata[c]=m
        levels[c]=m.market_tr
        ff=ys('tracking-fund',i)[0]
        fc=next(x for x in ff['funds'] if x['stockCode']==c)
        assert ff['snapshotDate']=='2026-12-24'
        f=raw(c,'fees')
        allin=float(re.search(r'基金运作综合费率（年化） ([\d.]+)%',f)[1])/100
        fee=[float(re.search(typ+r' (?:年费率 )?([\d.]+)%',f)[1])/100 for typ in ('管理费','托管费')]
        a=next(a for a in json.loads(raw(c,'all'))['Data'] if '资料概要' in a['TITLE'])
        t=m.tail(20)
        r={'code':c,'name':short[c],'index':i,'target':names[i],'size':fc['assetScale']/1e8,'allin':allin,'mgmt':fee[0],'custodian':fee[1],
            'doc':'https://fund.eastmoney.com/gonggao/'+c+','+a['ID']+'.html','docDate':a['PUBLISHDATEDesc'],
            'amt':(t.close*t.volume).mean()/1e4,'premium':(t.close/t.nav-1).abs().mean(),
            'distributions':m.dist.tail(252).sum(),'samples':len(m)}
        for n in [252,504,756]:
            if len(m)<=n:continue
            a=m.nav_tr.tail(n+1)
            r['ret'+str(n)]=a.iloc[-1]/a.iloc[0]-1
            r['mdd'+str(n)]=1-(a/a.cummax()).min()
            if i in levels:
                b=levels[i].reindex(a.index)
                r['te'+str(n)]=(a.pct_change()-b.pct_change()).std()*np.sqrt(252)
                r['gap'+str(n)]=r['ret'+str(n)]-(b.iloc[-1]/b.iloc[0]-1)
        details.append(r)
    csv(details,'funds')
    overlap=[]
    for c,b in [('510880','515180'),('159569','513830')]:
        i,j=mapping[c],mapping[b]
        x,y=weights[i],weights[j];s=x.index.intersection(y.index)
        a=funddata[c].nav_tr;bnav=funddata[b].nav_tr
        r=pd.concat([a.pct_change(),bnav.pct_change()],axis=1).dropna()
        overlap.append(dict(a=c,b=b,n1=len(x),n2=len(y),num=len(s),frac1=x[s].sum(),frac2=y[s].sum(),ov=np.minimum(x[s],y[s]).sum(),corr=r.tail(252).corr().iloc[0,1],fromDate=str(r.index[0].date()),samples=len(r),corrAll=r.corr().iloc[0,1],top1=x.nlargest(10).sum(),top2=y.nlargest(10).sum()))
    csv(overlap,'overlap')
    return rawval,levels,funddata,details,overlap
if __name__=='__main__':
    q,levels,funds,details,overlap=base()
    print(pd.DataFrame(details).drop(columns='doc').T.to_string())
    print(pd.DataFrame(overlap).T.to_string())
    for c in levels:print(c,levels[c].index[0],levels[c].index[-1])
