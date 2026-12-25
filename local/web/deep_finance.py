"""Local numerical checks. No model output is evaluated or executed."""
import importlib.util
from pathlib import Path
from decimal import Decimal as D
from datetime import date
import re
import research as R
import public_finance as F


def _tool(name):
    # The CLI tools print reports. Use a private module instance, not process-wide stdout redirection.
    spec=importlib.util.spec_from_file_location(name, Path(__file__).resolve().parents[2]/'tools'/(name+'.py'))
    mod=importlib.util.module_from_spec(spec)
    mod.print=lambda *args,**kwargs:None
    spec.loader.exec_module(mod)
    return mod


rigor=_tool('financial_rigor')
audit=_tool('report_audit')


def _ttm(code,r):
    eps=R.number(r.get('EPSJB'))
    period=r['REPORT_DATE'][:10]
    if period.endswith('12-31') or eps is None:
        return eps
    try:
        if r.get('_source')=='理杏仁本地库':
            from local_evidence import report_rows
            reports=report_rows(code)[0]
        else:reports=R.data(code,'MAINFINADATA',False)
        series={x['REPORT_DATE'][:10]:R.number(x.get('EPSJB')) for x in reports
                if (x.get('NOTICE_DATE') or '9999')[:10]<=date.today().isoformat()}
        y=str(int(period[:4])-1)
        return eps+series[y+'-12-31']-series[y+period[4:]]
    except (TypeError,KeyError,ValueError,OSError,ArithmeticError):
        return None


def facts(s):
    code=s['code']
    r,alt,history,other,_=F.extras(code)
    primary=r.get('_source','东方财富') if r else '东方财富'
    q=s.get('quote') or {}
    rows=s['rows'][:5]
    checks={}
    lines=['本地验算 · financial_rigor.py · 人民币；仅核算公开字段，非独立审计。']
    price=R.number(q.get('price'))
    checks['行情']=bool(price and price>0 and q.get('asof') and
                       0<=(date.today()-date.fromisoformat(q['asof'][:10])).days<=7 and not s.get('cached'))
    checks['连续五年年报']=len(rows)==5 and all(rows[i]['year']==rows[0]['year']-i for i in range(5)) and all(
        all(v.get(k)!=None for k in ('revenue','profit','eps','ocf')) for v in rows)
    checks['定期报告']=bool(r and 0<=(date.today()-date.fromisoformat(r['REPORT_DATE'][:10])).days<=200)
    ref={}
    if not r:
        return dict(text=lines[0]+'\n缺少最新定期报告，跳过估值。',checks=checks,refs=ref)
    end=r['REPORT_DATE'][:10]
    b=(alt or {}).get(end.replace('-',''),{})
    for label,key,second in [('本期营收','TOTALOPERATEREVE',b.get('BIZINCO' if r.get('ORG_TYPE')=='银行' else 'BIZTOTINCO')),
                             ('本期归母净利润','PARENTNETPROFIT',b.get('PARENETP',b.get('NETPARECOMPPROF')))]:
        a=R.number(r.get(key));other_val=R.number(second)
        checks[label+'双源']=False
        if a is not None and other_val is not None:
            values={primary:a/D('1e8'),'新浪':other_val/D('1e8')}
            ok=rigor.cross_validate(label,values,'亿元',1)['all_consistent']
            checks[label+'双源']=ok and abs(a-other_val)<=abs(a)*D('.01')
            ref[label]=[str(v) for v in values.values()]
            lines.append(f"{end} {label}：{values[primary]:.4f} 亿元（{primary}，新浪 {values['新浪']:.4f}）")
    if not price or price<=0:
        return dict(text='\n'.join(lines),checks=checks,refs=ref)
    if other and other[0].date().isoformat()==q['asof'][:10] and other[1]:
        ref['快照股价']=[str(price),str(other[1])]
        checks['收盘价双源']=abs(price-other[1])<=price*D('.01') and (
            abs((other[0]-F.datetime.fromisoformat(q['asof'])).total_seconds())<=120 or
            min(other[0].hour,F.datetime.fromisoformat(q['asof']).hour)>=15)
        lines.append(f"快照股价：{price} 元；新浪 {other[1]} 元（若收盘后异时，仅核同日收盘口径）。")
    else:
        checks['收盘价双源']=False
    shares=R.number(r.get('TOTAL_SHARE'));cap=R.number(q.get('market_cap'))
    checks['市值']=False
    if shares and cap and min(shares,cap)>0:
        calculated=price*shares/D('1e8')
        checks['市值']=rigor.verify_market_cap(price,shares,cap*D('1e8'),'元') and abs(calculated-cap)<=cap*D('.01')
        lines.append(f'市值：{price} 元 × {shares} 股（{end} 期末）= {calculated:.2f} 亿元；腾讯 {cap} 亿元。注意期后股本变化。')
    eps=_ttm(code,r)
    net=R.number(r.get('BPS'))
    valuation=rigor.verify_valuation(price,eps,net)
    for key,base,external in [('PE',eps,(history or {}).get(max(history)) if history else None),('PB',net,q.get('pb'))]:
        checks[key+'复核']=False
        if key not in valuation or base<=0:
            lines.append(key+' 分母缺失或非正，不作为估值锚。')
            continue
        result=price/base
        checks[key+'复核']=external is not None and abs(result-external)<=abs(result)*D('.02')
        lines.append(f'{key}：{price} ÷ {base} = {result:.3f}；外部值 {external if external is not None else "缺失"}。'
                     +('EPS 使用累计基本 EPS 拼接近似 TTM，需留意永续债、重述与股本口径。' if key=='PE' else '采用期末每股净资产。'))
    sample=[]
    if history:
        sample=sorted(p for t,p in history.items() if (max(history)-t).days<1826 and p is not None and p>0)
    checks['历史估值']=bool(len(sample)>=60 and (date.today()-max(history)).days<=7)
    scenario={}
    checks['三情景测算']=False
    if checks['历史估值'] and eps and eps>0 and shares and shares>0:
        # Reproducible stress test, not unsupported forward guidance.
        pe=[sample[int((len(sample)-1)*i/100)] for i in (75,50,0)]
        g=[D('0.10'),D('0'),D('-0.15')]
        rigor.three_scenario_valuation(price,eps,shares/D('1e9'),*g,*pe,years=3,currency='元')
        lines+=['三年机械压力情景（非目标价）：正 PE 样本 '+str(len(sample))+' 个，按 75%、50%、历史最低取值；增长为假设，并非预测。',
                '| 情景 | 年增长 | PE | 三年后 EPS | 情景价（元） |',
                '|---|---:|---:|---:|---:|']
        for label,rate,multiple in zip(('乐观','中性','悲观'),g,pe):
            future=eps*(1+rate)**3
            lines.append(f'| {label} | {rate:.0%} | {multiple:.3f} | {future:.4f} | {future*multiple:.2f} |')
        scenario=dict(bull_eps=str(eps*(1+g[0])**3),shares=str(shares))
        lines.append('压力表本身不含容量校验，也未论证基本面绝对底；不得把压力情景当作买入区间。')
        checks['三情景测算']=True
    else:
        lines.append('缺少有效 TTM 盈利、股本或历史 PE 样本，跳过三情景。')
    return dict(text='\n'.join(lines),checks=checks,refs=ref,scenario=scenario,primarySource=primary)


def audit_report(text,refs,seed,primary='东方财富'):
    from report_review import core_points,CORE
    sample=[dict(id=i,label=label,reported_value=float(v),unit=CORE[label],
                 line_number=line,raw_text=f'{label}：{v} {CORE[label]}')
            for i,(label,v,line) in enumerate(core_points(text),1)]
    missing=set(CORE)-{p['label'] for p in sample}
    tests=[];details=[]
    for p in sample:
        label=p['label']
        values=refs.get(label)
        test=dict(p)
        # Do not match values alone: different periods and units can have the same number.
        expected='元' if label=='快照股价' else '亿元'
        if values and re.search(r'[\d.]\s*'+expected+r'(?:\s|$|[，。；（])',p['raw_text']):
            test.update(fetched_value=values[0],fetched_source='腾讯' if label=='快照股价' else primary,
                        fetched_value2=values[1],fetched_source2='新浪')
        tests.append(test)
        details.append(f"- 第 {p['line_number']} 行 {label}：{p['reported_value']}；"+
                       ('对照 '+' / '.join(values) if test.get('fetched_source') else '口径未匹配，待人工查原文'))
    result=audit.render_verdict(tests) if tests else {}
    status=result.get('verdict','REVIEW')
    if missing or not tests or result.get('pending_count') or not result.get('total'):
        status='REVIEW' if status!='FAIL' else status
    if missing:details.append('未识别的标准字段或单位：'+'、'.join(sorted(missing)))
    summary=(f"report_audit.py · 核对本期营收、归母净利润及快照股价，共识别 {len(tests)} 条。其余正文数字未自动核对。"
             f"通过 {result.get('pass_count',0)}，失败 {result.get('fail_count',0)}，待核 {result.get('pending_count',0)}。"
             f"判决 {status}。仅与取数快照比对，不能取代独立审计。")
    return status,'\n'.join([summary]+details)


def capacity_test(text,inputs,count):
    """Check model-supplied, source-labelled assumptions, never execute them as code."""
    fallback='没有足够可回溯的 TAM、份额、归母净利率或每股盈利资料。乐观情景未经市场容量验证。'
    try:
        row=next(x for x in text.splitlines() if x.startswith('TAM_CHECK:'))
        fields=row.split(':',1)[1].split('|')
        if len(fields)!=4 or not re.fullmatch(r'S[1-9][0-9]{0,2}',fields[3].strip()):return False,fallback
        if int(fields[3].strip()[1:])>count:return False,fallback
        if not all(re.fullmatch(r'[0-9]{1,12}(?:\.[0-9]{1,8})?',v.strip()) for v in fields[:3]):return False,fallback
        market,share,margin=map(D,fields[:3])
        if not inputs or not (market>0 and 0<share<=1 and 0<margin<=1):return False,fallback
        revenue=D(inputs['bull_eps'])*D(inputs['shares'])/margin/D('1e8')
        ceiling=market*share*D('0.8')
        ok=revenue<=ceiling
        return ok,(f"乐观情景容量约束：隐含收入 {revenue:.2f} 亿元（EPS × 股数 ÷ 假设归母净利率 {margin:.2%}）；"
                   f"上限 {market} 亿元 × {share:.2%} × 80% = {ceiling:.2f} 亿元。"
                   +('未超限' if ok else '超限，不能沿用该乐观假设')+
                   f"。归母口径近似；假设来自模型摘录 [{fields[3].strip()}]，仅验算算式，原文、口径和适用性仍需人工核查。")
    except (StopIteration,ValueError,ArithmeticError,KeyError):
        return False,fallback
