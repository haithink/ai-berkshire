from common import *
import shutil
def comparisons(res,m,first,last,cap,ref,b,root):
    from report import run,summary,metric,export_csv
    from screen import actions
    from track import compare
    repair=json.loads((CACHE/'repair.json').read_text())
    res['repair']=repair
    res['etfs']=json.loads((OUT/'etf.json').read_text(encoding='utf8'))
    res['runs']={}
    fixed=m.q
    gate=repair['quarters']
    def record(name,keys):
        for k in keys:
            z=run(m,k,1,first,last,cap)
            stats=summary(z,ref)
            res['runs'].setdefault(k,{})[name]=[stats['annual'],stats['mdd'],stats['total'],stats['first'],len(z['trades'])]
            if any(e[2]=='退市核销' for e in z['events']):log('check delist',name,k,[e for e in z['events'] if e[2]=='退市核销'])
    old=json.loads((CACHE/'value.json').read_text(encoding='utf8'))
    m.q={t:dict(q,pb=gate[t]['indexPB']) for t,q in fixed.items()}
    record('proxy',['A1','A2','C2'])
    d=connect()
    new_actions=m.act
    m.act={(v.ex.date().isoformat(),v.code):(v.dv,v.bonus,str(v.pay)[:10]) for v in actions(d,'div').itertuples() if not v.bad and (v.dv or v.bonus)}
    m.q=json.loads((CACHE/'value-div.json').read_text(encoding='utf8'))
    record('noDiv',res['labels'])
    m.q={t:dict(q,pb=old[t]['pb']) for t,q in m.q.items()}
    record('noRepair',['A1','A2','C2'])
    m.q=fixed
    m.act=new_actions
    d.close()
    for k,v in res['tests'].items():
        stats=v['stats']
        res['runs'][k]['final']=[stats['annual'],stats['mdd'],stats['total'],stats['first'],len(v['trades'])]
    res['release']={'红利低波全收益':'2013-12-19','红利低波100全收益':'2017-05-26','中证红利全收益':'2008-05-26'}
    res['common']={}
    # Use the first common close after both index launches. No backfilled performances here.
    for start in sorted(set([max('2017-05-26',first),'2018-01-01','2019-01-01','2024-01-01'])):
        if start<first:continue
        loc=b.index.searchsorted(start)
        if start.endswith('01-01'):loc=max(0,loc-1)
        base=ref.iloc[loc:]
        values={}
        for key,v in {**res['tests'],**res['bench']}.items():
            a=pd.Series(v['nav'][loc:],index=base.index)
            s=metric(a,base)
            values[key]=[s['annual'],s['mdd'],s['sharpe'],s['total']]
        res['common'][start]=values
    res['rollingWin']={}
    for k,v in res['tests'].items():
        wins={}
        for bench,launch in res['release'].items():
            j=b.index.searchsorted(launch)
            x=np.array(v['nav'][j:]);y=np.array(res['bench'][bench]['nav'][j:])
            wins[bench]=[float(np.mean(x[n:]/x[:-n]>y[n:]/y[:-n])) if len(x)>n else None for n in (252,756,1260)]
        res['rollingWin'][k]=wins
    res['auditRows']=[[t,old[t]['pb'],gate[t]['pb'],gate[t]['priorPB'],gate[t]['indexPB'],gate[t]['coverage'],gate[t].get('lag',0),gate[t].get('newBook',0),gate[t].get('newStock',0)] for t in fixed if t>=first]
    shutil.copyfile(CACHE/'pb-details.csv',root/'pb-details.csv')
    export_csv(root/'pb-check.csv','信号日 旧全A 修复全A 沿用历史PB 中证全指 市值覆盖 沿用估值 更新净资产 新股',res['auditRows'])
    export_csv(root/'benchmark-check.csv','起算日 组合 年化 最大回撤 夏普 累计收益',[[t,k,*vals] for t,x in res['common'].items() for k,vals in x.items()])
    export_csv(root/'experiments.csv','组合 版本 年化 最大回撤 累计 首笔成交 成交数',[[k,f,*a] for k,v in res['runs'].items() for f,a in v.items()])
    export_csv(root/'etfs.csv','代码 名称 规模亿元 管理费百分数 托管费百分数 综合费率百分数 20日日均成交亿元 平均绝对折溢价 窗口 起始 截止 基金累计 指数累计 跟踪误差 收益差 相关系数 资料',[[v['code'],v['name'],v['size'],*v['rate'],v['allin'],v['turnover'],v['premium'],n,x['start'],x['end'],x['fund'],x['index'],x['te'],x['diff'],x['corr'],v['doc']] for v in res['etfs'] for n,x in zip([252,504,756],v['periods']) if x])
