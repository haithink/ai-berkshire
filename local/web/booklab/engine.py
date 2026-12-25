from market import *
from orders import rotation,rebalance
from broker import fill
from audit import audit

class Account:
    def __init__(self,m,name,cash,mult,atr_multiple):
        self.m,self.name,self.cash,self.mult=m,name,cash,mult
        self.atr_multiple=atr_multiple
        self.pos={}
        self.pending={}
        self.debits=[]
        self.trades=[]
        self.fails=[]
        self.events=[]
        self.closed=[]
        self.pnl=defaultdict(float)
        self.watch=[]
        self.target=None
        self.flow=0.
        self.n=30 if name.startswith('A') else 15 if name=='C1' else 10
    def value(self):
        return sum(p['q']*p['last'] for p in self.pos.values())
    def due(self):return sum(x[1] for x in self.debits)
    def equity(self):return self.cash+self.value()+self.due()
    def move(self,x):
        self.cash+=x
        self.flow+=x
    def close(self,c,t):
        p=self.pos.pop(c)
        self.closed.append([c,p['start'],t,round(p['net'],2),round(p['net']/p['spent'],6),self.m.t[t]-self.m.t[p['start']],self.name])
        self.pending.pop(c,None)
    def actions(self,t,i):
        m=self.m
        self.flow=0.
        for c,p in list(self.pos.items()):
            j=m.j[c]
            end=m.u.info[c][1]
            if c=='600068' and '2021-09-13'<=t<'2021-09-28':
                # Entitlement pending listing. Carry the last observed value, block new trades.
                self.pending.pop(c,None)
                continue
            if (c,t) in {('000748','2017-01-18'),('600068','2021-09-28')}:
                # SZSE 2017-014: 0.5424 old shares for one Great Wall Computer share.
                new,ratio,reason=('000066',1/.5424,'每 0.5424 股换 1 股') if c=='000748' else ('601868',4.4337,'每 1 股换 4.4337 股')
                qty=int(p['q']*ratio+.5)
                self.events.append([t,c,'换股至 '+new,qty])
                carry=self.pnl.pop(c,0.)
                self.pnl[new]+=carry
                del self.pos[c]
                self.pending.pop(c,None)
                if new in self.pos:
                    target=self.pos[new]
                    target['q']+=qty
                    target['net']+=p['net']
                    target['spent']+=p['spent']
                else:
                    p.update(q=qty,last=p['last']/ratio)
                    self.pos[new]=p
                self.pending[new]=(t,0,'换股后退出',reason)
                continue
            if end and end<=t:
                self.events.append([t,c,'退市核销',-round(p['last']*p['q'],2)])
                self.close(c,t)
                continue
            event=m.act.get((t,c))
            if event:
                dv,bonus,pay=event
                shares=p['q']
                amt=shares*dv
                p['q']=int(shares*(1+bonus)+.5)
                p['last']=max(.01,(p['last']-dv)/(1+bonus))
                p['net']+=amt
                self.pnl[c]+=amt
                if amt:self.debits.append((pay if pay!='NaT' else t,amt))
                self.events.append([t,c,'分红送转',round(amt,2),p['q']-shares])
                p['event']=t
            cf=m.cf[i,j]
            if np.isfinite(cf) and cf!=1:
                # If no matching distribution records, use ex-right reference quantity.
                if not event and not (p.get('event') and p['event']>p['quote']):
                    p['q']=max(1,int(p['q']*cf+.5))
                    p['last']/=cf
                    self.events.append([t,c,'因子折股估算',round(cf,6)])
        for day,amt in self.debits:
            if day<=t:self.move(amt)
        self.debits=[x for x in self.debits if x[0]>t]
    def execute(self,t,i,buy,budget=None):
        m=self.m
        for c,(signal,target,why,detail) in list(self.pending.items()):
            j=m.j[c]
            p=self.pos.get(c)
            op=m.o[i,j]
            if t<=signal:continue
            if buy and not np.isfinite(op):
                self.fails.append([signal,t,c,'无开盘价'])
                if target>0 and i-m.t[signal]>=5:self.pending.pop(c)
                continue
            if not np.isfinite(op):continue
            old=p['q'] if p else 0
            q=int(target/op)-old
            if (q>0)!=buy:continue
            if q==0:
                self.pending.pop(c,None)
                continue
            if buy and (not m.u.listed(c,t) or m.u.st(c,t) or (not p and len(self.pos)>=self.n)):
                self.fails.append([signal,t,c,'风险警示或仓位已满'])
                self.pending.pop(c,None)
                continue
            up,down=m.limits(c,t,m.ref[i,j])
            funds=self.cash if budget is None else min(self.cash,max(0.,budget-self.value()))
            qty,px,fee,tax,reason=fill(c,t,buy,abs(q),old,float(funds),op,m.liq[i,j],up,down,self.mult)
            # Do not increase target after a partial sale. Exit orders survive suspensions.
            if target or qty==old:self.pending.pop(c,None)
            if not qty:
                self.fails.append([signal,t,c,reason])
                continue
            amt=px*qty
            amount=(-amt if buy else amt)-fee-tax
            self.move(amount)
            self.pnl[c]+=amount
            if not p:
                p=self.pos[c]=dict(start=t,last=op,q=0,net=0.,spent=0.,cost=px*m.adj[i,j],high=px*m.adj[i,j],quote=t,stop=0.)
            if self.name=='B3' and buy:
                k=m.w[signal]
                if np.isfinite(m.atr[k,j]):p['atr']=m.atr[k,j]
            p['q']+=qty if buy else -qty
            p['net']+=amount
            if buy:p['spent']-=amount
            self.trades.append([signal,t,c,'买' if buy else '卖',qty,round(px,5),fee,tax,round(abs(px-op)*qty,2),why,detail,self.name])
            if p['q']==0:self.close(c,t)
            assert self.cash>=-.001
    def mark(self,t,i):
        for c,p in self.pos.items():
            j=self.m.j[c]
            price=self.m.c[i,j]
            if np.isfinite(price):
                p['last']=price
                p['quote']=t
                p['high']=max(p['high'],price*self.m.adj[i,j])
    def signal(self,t,i,budget=None):
        m,name=self.m,self.name
        eq=budget if budget is not None else self.equity()
        q=m.q.get(t)
        w=m.w.get(t)
        def put(c,target,why,detail=''):
            self.pending[c]=(t,target,why,detail)
        if name[0]=='A':
            if not q:return
            self.pending.clear()
            picks=q['relax' if name in ('A2','A4') else 'pick']
            gate=name in ('A3','A4') or (q['pb'] is not None and q['pb']<2)
            held={c:p['last']*p['q'] for c,p in self.pos.items()}
            for c,tgt in rebalance(held,picks,eq,self.n,gate).items():
                if tgt:
                    s,pb,pe,dv,score=q['details'][c]
                    put(c,tgt,'季度入选或再平衡',f'{s} · PB {pb} · PE {pe} · 息 {dv:.2%} · 总分 {score}')
                else:put(c,0,'季度落选')
            return
        exits={}
        if name=='C1' and q:
            for c in list(self.pending):
                if c not in self.pos and c not in q['top']:self.pending.pop(c)
            self.watch=q['top']
            exits={c:'季度资格丧失' for c in self.pos if c not in self.watch}
        for c,p in self.pos.items():
            j=m.j[c]
            if w is not None and m.sell[w,j]==1:exits[c]='第四阶段'
            val=m.c[i,j]*m.adj[i,j]
            if name=='B2' and val<=.92*p['cost']:exits[c]='收盘止损 8%'
            if name=='B3':
                if w is not None and np.isfinite(m.atr[w,j]):p['atr']=m.atr[w,j]
                if 'atr' in p:p['stop']=max(p['stop'],p['high']-self.atr_multiple*p['atr'])
                if val<=p['stop']:exits[c]='ATR 跟踪止损'
        for c,why in exits.items():
            if c not in self.pending or self.pending[c][1]>0:put(c,0,why)
        if w is None:return
        details={}
        for c,r,v,s in m.en[t]:
            if m.u.listed(c,t) and not m.u.st(c,t):
                details[c]=f'相对强弱 {r:.2%} · 量比 {v:.2f} · 均线变化 {s:.2%}'
        if name=='C1':
            details={c:details.get(c,'第二阶段') for c in self.watch if c in details or m.stage[w,m.j[c]]==1}
        for c,tgt in rotation(self.pos,{c for c,o in self.pending.items() if o[1]==0},details,self.n,eq).items():
            if tgt:put(c,tgt,'价值与趋势' if name=='C1' else '放量突破',details[c])

def run(m,name,mult=1,first='2012-12-31',last='2026-12-18',capital=1000000,atr_multiple=3):
    dates=m.b.loc[first:last].index.tolist()
    names=['A1','B1'] if name=='C2' else [name]
    acc=[Account(m,n,capital/len(names),mult,atr_multiple) for n in names]
    nav=[]; cash=[]; held=[]; flows=[]; count=[]; snapshots=[]; sectors=[]
    for z,t in enumerate(dates):
        i=m.t[t]
        if z:
            for a in acc:
                a.actions(t,i)
                a.execute(t,i,False)
            if len(acc)==2 and dates[z-1] in m.q:
                x,y=acc
                diff=(x.equity()-y.equity())/2
                transfer=min(x.cash,max(-y.cash,diff))
                x.move(-transfer)
                y.move(transfer)
            for a in acc:
                a.execute(t,i,True)
                a.mark(t,i)
            flows.append(sum(a.flow for a in acc))
        eq=sum(a.equity() for a in acc)
        nav.append(eq)
        cash.append(sum(a.cash for a in acc))
        held.append(sum(a.value()+a.due() for a in acc))
        count.append(len(set(c for a in acc for c in a.pos)))
        if z==len(dates)-1 or dates[z+1][:7]!=t[:7]:
            sec=defaultdict(float)
            for a in acc:
                for c,p in a.pos.items():
                    value=p['last']*p['q']
                    s=m.sector(t,c)
                    sec[s]+=value/eq
                    snapshots.append([t,c,p['q'],round(value,2),round(value/eq,6),s,a.name])
            sectors.append([t,dict(sec)])
        for a in acc:
            budget=None
            if len(acc)==2 and t in m.q:
                budget=eq/2
                if a.name=='B1':
                    # Restore the trend sleeve's relative weights, including cash.
                    factor=budget/max(1,a.equity())
                    for c,p in a.pos.items():
                        if c not in a.pending:a.pending[c]=(t,p['last']*p['q']*factor,'子组合再平衡','')
            a.signal(t,i,budget)
    audit(nav,cash,held,flows)
    pnl=defaultdict(float)
    for a in acc:
        for c,v in a.pnl.items():pnl[c]+=v
        for c,p in a.pos.items():pnl[c]+=p['last']*p['q']
    assert abs(sum(pnl.values())+capital-nav[-1])<.05
    def both(key,k=0):return sorted([r for a in acc for r in getattr(a,key)],key=lambda row:row[k])
    return dict(nav=nav,cash=cash,count=count,trades=both('trades',1),events=both('events'),fails=both('fails',1),
        closed=both('closed',2),snapshots=snapshots,sectors=sectors,pnl=dict(pnl),
        pending=[[a.name,c,*o] for a in acc for c,o in a.pending.items()])
