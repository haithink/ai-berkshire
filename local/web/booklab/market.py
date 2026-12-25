from screen import *
from collections import defaultdict
class Tape:
    def __init__(self):
        d=connect()
        self.u=Universe(d)
        self.b=benchmarks(d)
        self.days=list(self.b.index)
        self.codes=sorted(self.u.info)
        self.j={c:i for i,c in enumerate(self.codes)}
        self.t={t:i for i,t in enumerate(self.days)}
        self.q=json.loads((CACHE/'value-combined.json').read_text(encoding='utf8'))
        self.en=json.loads((CACHE/'entry.json').read_text())
        self.w={t:i for i,t in enumerate(self.en)}
        self.ind=sectors(d).fillna('未知').to_dict()
        self.act={}
        for r in actions(d).itertuples():
            if not r.bad and (r.dv or r.bonus):
                self.act[(r.ex.date().isoformat(),r.code)]=(r.dv,r.bonus,str(r.pay)[:10])
        log('loading daily tape')
        def load(key,fields,rows,dim):
            target=[np.full((len(rows),len(self.codes)),np.nan,dtype=typ) for typ in dim]
            sql=f"select code,dt::varchar as day,{fields} from {tab(key)}"
            cur=d.execute(sql)
            while True:
                x=cur.fetch_df_chunk(160)
                if x.empty:break
                x=x[x.day.isin(rows)]
                a=x.day.map(rows).to_numpy(dtype=int)
                b=x.code.map(self.j).to_numpy(dtype=int)
                for k,m in enumerate(target):m[a,b]=x.iloc[:,k+2]
            return target
        self.o,self.c,self.liq,self.ref,self.adj,self.cf=load('daily','o,c,liquidity,prev/coalesce(cf,1),adj,coalesce(cf,1)',self.t,['d','d','f','d','d','d'])
        self.sell,self.stage,self.rs,self.atr=load('weeks','sell,stage,rs,atr',self.w,['f']*4)
        d.close()
        log('tape ready')
    def sector(self,t,c):return self.ind.get(min(int(t[:4])-1,max(self.ind)),{}).get(c) or '未知'
    def limits(self,c,day,ref):
        if not np.isfinite(ref) or ref<=0:return 1e7,.01
        r=.30 if c.startswith(('9','8','4')) else .20 if c.startswith('68') or (c.startswith('30') and day>='2020-08-24') else .05 if self.u.st(c,day) else .10
        return tuple(int(ref*(1+x)*100+.5000001)/100 for x in (r,-r))
