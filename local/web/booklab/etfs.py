from common import *
from track import compare
import re,urllib.request
def get(url):
    req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0','Referer':'https://fundf10.eastmoney.com/'})
    return urllib.request.urlopen(req,timeout=12).read().decode('utf-8-sig')

DOCS={'515180':('AN202611171831794202',.20),'515080':('AN202611261832075274',.30),'515890':('AN202606251823857638',.26),'560020':('AN202609171829526396',.75),'159581':('AN202610191830688907',.61),'159589':('AN202610201830724188',.55)}
def load():
    d=connect()
    idx=dict(d.execute(f"""select day,cast(body->>'close' as double) from '{P.as_posix()}/index/total-return/000922.parquet' order by day""").fetchall())
    b=pd.Series(idx);b.index=pd.to_datetime(b.index)
    funds=json.loads(d.execute(f"select body from '{P.as_posix()}/index/tracking-fund/000922.parquet'").fetchone()[0])
    data=[]
    for row in funds['funds']:
        if 'ETF' not in row['shortName'] or '联接' in row['shortName']:continue
        c=row['stockCode']
        source=f'https://fundf10.eastmoney.com/jbgk_{c}.html'
        url=f'https://fund.eastmoney.com/pingzhongdata/{c}.js'
        fee=' '.join(re.sub(r'<[^>]+>',' ',get(source)).split())
        rate=re.search(r'管理费率 ([0-9.]+)%.*?托管费率 ([0-9.]+)%',fee)
        assert '跟踪标的 中证红利指数' in fee
        js=get(url)
        assert re.search(r'fS_code\s*=\s*"'+c+'"',js)
        nav=json.loads(re.search(r'Data_netWorthTrend\s*=\s*(\[.*?\]);',js).group(1))
        cum=dict(json.loads(re.search(r'Data_ACWorthTrend\s*=\s*(\[.*?\]);',js).group(1)))
        df=pd.DataFrame([(x['x'],x['y'],cum.get(x['x']),x.get('equityReturn')) for x in nav],columns=['date','nav','cum','change'])
        df.index=pd.to_datetime(df.date,unit='ms',utc=True).dt.tz_convert('Asia/Shanghai').dt.tz_localize(None).dt.normalize()
        df=df.sort_index().loc[:b.index[-1]]
        assert df.index.is_unique
        cash=(df['cum']-df.nav).diff().round(5)
        ret=(df.nav+cash)/df.nav.shift()-1
        assert (ret-df.change/100).abs().tail(min(len(df)-30,756)).max()<0.000051
        sec=('1.' if c.startswith('5') else '0.')+c
        kl='https://push2his.eastmoney.com/api/qt/stock/kline/get?secid='+sec+'&klt=101&fqt=0&lmt=25&end=20261223&fields1=f1,f2,f3,f4,f5,f6&fields2=f51,f52,f53,f54,f55,f56,f57'
        q=json.loads(get(kl))['data']['klines']
        days=[s.split(',') for s in q][-20:]
        assert len(days)==20 and [v[0] for v in days]==list(b.index[-20:].strftime('%Y-%m-%d'))
        turnover=np.mean([float(s[6]) for s in days])/1e8
        premium=np.mean([abs(float(s[2])/df.at[pd.Timestamp(s[0]),'nav']-1) for s in days])
        assert df['cum'].notna().tail(757).all()
        x=(ret.fillna(0)+1).cumprod()
        m=[compare(x,b,n) for n in [252,504,756]]
        print(c,round(turnover,4),round(premium,5),m[0]["te"])
        aid,allin=DOCS[c]
        data.append(dict(allin=allin,doc='https://fund.eastmoney.com/gonggao/'+c+','+aid+'.html',code=c,name=row['shortName'].split('（')[0],size=row['assetScale']/1e8,rate=list(map(float,rate.groups())),date=funds['snapshotDate'],url=source,navurl=url,turnover=turnover,premium=premium,marketurl=kl,periods=m))
    (OUT/'etf.json').write_text(json.dumps(data,ensure_ascii=False,allow_nan=False),encoding='utf8')
if __name__=='__main__':load()
