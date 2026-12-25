from math import isfinite
from datetime import date as _date

def fill(code,date,buy,qty,available,cash,op,volume,limit_up,limit_down,mult=1):
    def ret(n=0,p=0,c=0,t=0,r=""): return (n,p,c,t,r)
    if not isinstance(code,str) or len(code)!=6 or not code.isdigit(): return ret(r="代码无效")
    try:
        y,m,d=map(int,date.split("-")); _date(y,m,d)
    except: return ret(r="日期无效")
    try:
        if not all(map(isfinite,(op,volume,limit_up,limit_down,cash))) or op<=0 or volume<=0 or limit_up<=0 or limit_down<=0: return ret(r="开盘价或零量")
    except: return ret(r="参数无效")
    if not isinstance(qty,(int,float)) or qty<=0 or not isinstance(available,(int,float)) or available<0 or not isinstance(cash,(int,float)) or cash<0: return ret(r="数量或资金无效")
    if buy and op>=limit_up: return ret(r="开盘涨停不买")
    if not buy and op<=limit_down: return ret(r="开盘跌停不卖")
    q=int(qty)
    if q<=0: return ret(r="数量不足")
    cap=int(volume*0.01)
    if cap<=0: return ret(r="零量")
    special=code.startswith(('688','689','9','8','4'))
    floor=200 if code.startswith(('688','689')) else 100
    q=min(q,cap) if buy else min(q,cap,int(available))
    if buy or q!=available:
        if not special:q=q//100*100
        if q<floor:return ret(r="不足交易单位")
    if q<=0:return ret(r='可卖不足')
    slip=0.0005*mult
    if buy:
        px=min(op*(1+slip),limit_up)
    else:
        px=max(op*(1-slip),limit_down)
    if px<=0: return ret(r="价格无效")
    rate=.003 if '2007-05-30'<=date<'2008-04-24' else .002 if date<'2005-01-24' else .001 if date<'2023-08-28' else .0005
    if buy:
        def fee(n):
            amt=px*n
            cm=max(5,amt*0.00025)*mult
            return amt+round(cm,2)+(round(amt*rate*mult,2) if date<'2008-09-19' else 0)
        lo,hi=0,q
        while lo<hi:
            mid=(lo+hi+1)//2
            if fee(mid)<=cash:lo=mid
            else:hi=mid-1
        q=lo if special else lo//100*100
        if q<floor:return ret(r='资金不足')
        amt=px*q; cm=max(5,amt*0.00025)*mult
        return ret(q,px,round(cm,2),round(amt*rate*mult,2) if date<"2008-09-19" else 0.0,"成交")
    else:
        amt=px*q
        cm=max(5,amt*0.00025)*mult
        tax=amt*rate*mult
        return ret(q,px,round(cm,2),round(tax,2),"成交")
