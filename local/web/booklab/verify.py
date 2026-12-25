from report import *
from orders import _test_rotation,_test_rebalance

def tests():
    _test_rotation()
    _test_rebalance()
    t=pd.date_range('2010-01-01',periods=72,freq='W')
    c=pd.DataFrame({'A':[10.]*69+[12.,14.,15.]},index=t)
    v=c*0+1
    v.iloc[69:]=[ [4.],[12.],[36.] ]
    b=pd.Series(np.arange(72)+500,index=t)
    f=weekly(c,c,c,v,b)
    assert f[0].iloc[69,0] and not f[0].iloc[70:,0].any()
    c.iloc[70:]=.1
    g=weekly(c,c,c,v,b)
    for x,y in zip(f,g):pd.testing.assert_frame_equal(x.iloc[:70],y.iloc[:70])
    c.iloc[58]=np.nan
    assert not weekly(c,c,c,v,b)[0].iloc[69,0]
    df=pd.DataFrame({'pb':[1,1,.9],'pe':[0,-3,4],'sector':['x','x','x'],'yield365':[.04,.05,.03],'eq':[6e10]*3,'profit':1,'profit10':8,'cash':1,'cash10':9,'peak':1.3},index=list('abc'))
    ranked,pick=rank_value(df,True,30,1)
    assert len(pick)==1 and ranked.loc['a','rank_pe']==3 and ranked.loc['b','rank_pe']==3
    assert market_gate(pd.DataFrame({'pb':[1,None],'mc':[999,1]}))[2]==1
    assert market_gate(pd.DataFrame({'pb':[1,None],'mc':[1,999]}))[2] is None
    for date,tax in [('2023-08-25',10),('2023-08-28',5)]:
        assert abs(fill('000001',date,False,1000,1000,0,10,2e5,11,9)[3]-tax)<.02
        assert fill('000001',date,True,1000,0,10000,11,2e5,11,9)[0]==0
        assert fill('688001',date,True,199,0,10000,10,2e5,11,9)[0]==0
        assert fill('000001',date,True,1000,0,10000,10,2e5,11,9)[0]==900
    n=pd.Series([10,12,9,11,12],index=pd.to_datetime(['2020-12-31','2021-01-04','2021-01-05','2021-02-01','2021-02-02']))
    s=metric(n,n)
    assert abs(s['years']['2021']-.2)<1e-10 and s['mdd']==.25 and s['recovery']==2 and s['excess']==0
    assert abs(s['months']['2021-01']+.1)<1e-10
    print('logic checks passed')
if __name__=='__main__':tests()
