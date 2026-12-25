"""Deterministic forward paper accounts. Frozen picks, no external cash or automatic rebalancing."""
from decimal import Decimal,ROUND_FLOOR
from paper_metrics import metrics
from paper_store import encode
D=lambda x:Decimal(str(x))
def buy(budget,op,volume,high,low):
    if min(op,volume)<=0 or abs(high-low)<1e-9:return None
    price=D(op)*D('1.00025')
    lots=int((D(budget)/price/100).to_integral_value(rounding=ROUND_FLOOR))*100
    while lots>0:
        value=D(lots)*price;commission=max(D(5),value*D('.00025'))
        if value+commission<=D(budget):return dict(shares=lots,price=float(price),gross=float(value),fee=float(commission),spent=float(value+commission),open=op)
        lots-=100
    return None
def rebuild(c,cohort):
    ident,name,kind,created,capital,rule=tuple(cohort)
    start=created[:10]
    # No fills on or before the recorded decision date.
    days=[r[0] for r in c.execute('select day from sessions where day>? order by day',(start,))]
    picks=[dict(r) for r in c.execute('select * from picks where cohort=? order by code',(ident,))]
    history={p['code']:{r[0]:__import__('json').loads(r[1]) for r in c.execute('select day,body from bars where code=? and day>? order by day',(p['code'],start))} for p in picks}
    positions={p['code']:dict(code=p['code'],name=p['name'],budget=capital*p['weight'],value=0.,age=0,waits=0,state='pending',last=None,fill=None,fee=0.) for p in picks}
    cash=float(capital);curve=[]
    c.execute('delete from orders where cohort=?',(ident,))
    c.execute('delete from nav where cohort=?',(ident,))
    for day in days:
        issues=[]
        for p in picks:
            pos=positions[p['code']];bar=history[p['code']].get(day)
            if pos['state']=='pending':
                pos['waits']+=1
                fill=buy(pos['budget'],bar['open'],bar['volume'],bar['high'],bar['low']) if bar else None
                if fill:
                    pos.update(fill=day,state='holding',shares=fill['shares'],entry=fill['price'],fee=fill['fee'],spent=fill['spent'])
                    cash-=fill['spent']
                    # Initial close value uses raw entry and close, after slippage and commission.
                    pos['value']=fill['shares']*bar['close']
                    pos['last']=day
                    c.execute('insert into orders values(?,?,?,?)',(ident,p['code'],day,encode(fill)))
                elif pos['waits']>=5:
                    pos['state']='unfilled'
                else:issues.append(p['code']+' 等待可模拟成交日线')
            elif pos['state']=='holding':
                if bar and bar.get('previous')==pos['last'] and bar['return'] is not None:
                    pos['value']*=1+bar['return'];pos['last']=day
                    if bar.get('gap'):issues.append(p['code']+' 行情曾跨日，期间回撤不完整')
                elif bar and day==pos['last']:pass
                else:issues.append(p['code']+' 估值沿用 '+str(pos['last']))
            if pos['state']=='unfilled':issues.append(p['code']+' 前5个交易日未能建仓，保留分配现金')
        total=cash+sum(p['value'] for p in positions.values())
        assert cash>=-.00001 and total>0
        # A gap is never hidden by a zero price or by dropping a security.
        row=dict(day=day,total=round(total,6),cash=round(cash,6),issues=issues,positions=[dict(p) for p in positions.values()])
        curve.append(row)
        c.execute('insert into nav values(?,?,?)',(ident,day,encode(row)))
    return curve
def performance(curve,capital):
    if not curve:return dict(total=0.,mdd=0.,days=0,annual=None,vol=None,horizons={},quality='等待建仓',assessment='等待下一个有效 A 股交易日',last=None)
    m=metrics([r['total'] for r in curve],capital)
    latest=curve[-1]
    clean=all(not r['issues'] for r in curve)
    if m['mdd']>=.2:assessment='触发20%回撤观察线'
    elif not clean:assessment='数据或建仓不完整，暂不评价'
    elif len(curve)<126:assessment='不足126个交易日，继续观察'
    else:assessment='待结合同期基准评价'
    horizons={}
    for n in (21,63,126,252):
        if len(curve)>=n:
            prev=capital if len(curve)==n else curve[-n-1]['total']
            horizons[str(n)]=latest['total']/prev-1
    m.update(horizons=horizons,quality='完整' if clean else '有缺口',assessment=assessment,last=latest)
    return m
