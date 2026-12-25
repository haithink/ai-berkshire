"""Additional trading simulation with tradable units, dividend accrual and payment."""
from engine import *
def runlots():
    sig=pd.read_csv(OUT/'signals.csv',dtype={'index':str})
    records=[];logs=[]
    for c,i in mapping.items():
        hk=c in ('159569','513830')
        y=3 if hk else 5
        start='2025-04-01' if hk else '2020-01-01'
        m=pd.DataFrame(json.loads(raw(c,'daily')));m.index=pd.to_datetime(m.day)
        m=m.loc[start:cut,['open','close']].astype(float)
        s=sig[(sig['index']==i)&(sig.lookback==y)&(sig['exec']>=start)].set_index('exec')
        schedule={pd.Timestamp(k):(v.weight,v.score,v.end) for k,v in s.iterrows()}
        ss=' '.join(re.sub('<[^>]+>',' ',raw(c,'div')).split())
        di={pd.Timestamp(dt):(float(v)/10,pd.Timestamp(pay)) for dt,v,pay in re.findall('(20..-..-..) 每10份派现金([0-9.]+)元 (20..-..-..)',ss)}
        assert m.index[0] in schedule and len(schedule)==len(m.index.to_period('M').unique())
        for capital in [20000,100000]:
            for minimum in [0,5]:
                for kind in ['hold','tactical','pbOnly','static']:
                    n=0;cash=capital;payments={};hist=[cash];charges=0;filled=0
                    def friction(value):return max(minimum,value*.00025)+value*.00025 if value>0 else 0.
                    prev=m.index[0]
                    for dt,op,close in m.itertuples(name=None):
                        cash*=(1.015)**((dt-prev).days/365);prev=dt
                        if dt in di:
                            dividend,pay=di[dt];assert pay>=dt
                            payments[pay]=n*dividend
                        # Payments become investable only after payable date
                        if dt in schedule:
                            w,p,end=schedule[dt]
                            if kind=='hold':w=1.
                            if kind=='static':w=.75
                            if kind=='pbOnly':w=target(s.at[str(dt.date()),'pbRank'])
                            v=cash+n*op
                            lots=int((v*w)/op/100)*100
                            while lots>n and (lots-n)*op+friction((lots-n)*op)>cash:
                                lots-=100
                            a=(lots-n)*op
                            if a:
                                fee=friction(abs(a));cash-=a+fee;charges+=fee;filled+=1
                                logs.append(dict(code=c,capital=capital,minimum=minimum,kind=kind,signal=end,date=dt.date(),open=op,delta=lots-n,target=w,cost=fee,cash=cash))
                                n=lots
                                assert abs(v-cash-n*op-fee)<1e-7
                        cash+=payments.pop(dt,0)
                        assert cash>=0 and n>=0 and n%100==0 and all(x>dt for x in payments)
                        hist.append(cash+n*close+sum(payments.values()))
                    ann=(hist[-1]/capital)**(365/(m.index[-1]-m.index[0]).days)-1
                    records.append(dict(code=c,start=str(m.index[0].date()),capital=capital,minimum=minimum,kind=kind,annual=ann,mdd=1-np.min(hist/np.maximum.accumulate(hist)),terminal=hist[-1],charges=charges,count=filled))
    csv(records,'lots');csv(logs,'lot-orders')
    return records
if __name__=='__main__':
    x=runlots()
    print(pd.DataFrame(x).query('capital==20000 and minimum==5').round(5).to_string(index=False))
