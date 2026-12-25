"""Read-only, dated checks of stored reports. No calls to model or market services."""
import json
import re
from datetime import date, datetime
from decimal import Decimal as D
from research import CODE
from lxr_api import data_day

N=r'[-+−]?(?:\d{1,3}(?:[,，]\d{3})+|\d+)(?:\.\d+)?'
DAY=r'\d{4}-\d\d-\d\d'
CORE={'本期营收':'亿元','本期归母净利润':'亿元','快照股价':'元'}
FIELDS={'本期营收':'ps.toi','营业收入':'ps.oi','本期归母净利润':'ps.npatshaoehopc',
        '经营现金流净额':'cfs.ncffoa','基本 EPS':'ps.beps','营业利润':'ps.op'}
TIERS=('激进型','稳健型','保守型')

def decimal(v):
    return D(str(v).replace(',','').replace('，','').replace('−','-'))

def core_points(text):
    # Only the labelled output requested by the research workflow. Never infer a
    # metric from a number in a scorecard, a strategy paragraph or a projection.
    inside=False
    for i,line in enumerate(text.splitlines(),1):
        if line.strip().startswith(('~~~','```')):
            inside=not inside
            continue
        if inside:continue
        clean=line.replace('**','').strip()
        m=re.match(r'^(?:[-*]\s+)?(本期营收|本期归母净利润|快照股价)\s*[:：]\s*('+N+r')\s*(亿元|元)(?=$|[\s，,。；;（(\[【/])',clean)
        if m and CORE[m[1]]==m[3]:
            yield m[1],decimal(m[2]),i

def bands(text):
    seen={}
    for line in text.replace('**','').splitlines():
        cells=[s.strip() for s in re.split('[|｜]',line.strip().strip('|｜'))]
        if len(cells)!=3 or cells[0] not in TIERS or cells[0] in seen:continue
        raw=cells[-1].strip()
        span=re.match(r'^(?:人民币|CNY|￥)?\s*(\d+(?:\.\d+)?)\s*(?:元(?:/股)?)?\s*[-~～至—–−]\s*(\d+(?:\.\d+)?)\s*元(?:/股)?(?=$|[\s（(，,；;【\[])',raw)
        ok=span and 0<D(span[1])<=D(span[2]) and not re.search('港元|美元|USD|HKD|ADS|ADR',raw,re.I)
        seen[cells[0]]=f'{span[1]}–{span[2]} 元' if ok else ('仅观察条件' if re.search('观察区|观察阈值',raw) else '无明确区间')
        if len(seen)==3:break
    return [{'name':key,'text':seen.get(key,'未提取到区间'),'valid':seen.get(key,'').endswith(' 元')} for key in TIERS]

def local_rows(center,code,kind,days):
    if not CODE.fullmatch(code) or kind not in ('fs','candlestick','fundamental') or not days:return {}
    try:
        with center.disk:
            center.check()
            path=center.parquet/kind/(code+'.parquet')
            if not path.is_file() and kind in ('fs','fundamental'):
                path=center.parquet/('fs-core' if kind=='fs' else 'value-core')/(code+'.parquet')
            if not path.is_file() or path.is_symlink() or path.parent.is_junction() or path.parent.is_symlink():return {}
            entries=center.sql().execute('select day,body from read_parquet(?) where day in (select unnest(?))',
                                          [str(path),sorted(days)]).fetchall()
        found={}
        for day,raw in entries:
            row=json.loads(raw,parse_float=D)
            if day in found or row.get('stockCode')!=code or data_day(row['date'])!=day or row.get('currency','CNY')!='CNY':
                found[day]={}
            else:found[day]=row
        return found
    except Exception:
        return {}

def field_value(row,field):
    group,key=field.split('.')
    v=row.get('q',{}).get(group,{}).get(key,{}).get('t')
    if not isinstance(v,(D,float,int)) or isinstance(v,bool):return None
    return D(str(v))/(1 if field=='ps.beps' else 100000000)

def check(label,value,day,unit,source,actual,origin,extra=''):
    # Compare at the precision printed by the author, allowing either rounding of a tie.
    status='pending'
    if actual is not None:
        status='match' if abs(value-actual)<=D('0.5').scaleb(value.as_tuple().exponent) else 'diff'
    return dict(label=label,value=format(value,'f'),day=day,unit=unit,source=source,
                actual=format(actual,'.8f').rstrip('0').rstrip('.') if actual is not None else '',
                origin=origin,status=status,note=extra)

def stock_code(r,text):
    code=str(r.get('code') or '').strip()
    if CODE.fullmatch(code):return code
    title=re.search(r'(?m)^#\s+(.+)$',text)
    name=r.get('name','')
    if not code and title and name and name in title[1]:
        codes=re.findall(r'(?<!\d)(\d{6})(?!\d)',title[1])
        if len(codes)==1 and CODE.fullmatch(codes[0]):return codes[0]
    return ''

def claims(r,text,snapshot):
    # Each tuple contains the dated disclosure and its provenance within the report.
    result=[]
    def add(label,val,day,unit,origin):
        if day and not any(x[0]==label and x[2]==day and x[1]==decimal(val) for x in result):
            result.append((label,decimal(val),day,unit,origin))
    period=re.search(r'最新可得定期报告 · ('+DAY+r')',snapshot)
    end=period[1] if period else ''
    quote=re.search(r'腾讯行情 ('+DAY+r') (\d\d:\d\d):\d\d · 股价 ('+N+r') 元',snapshot)
    close=quote[1] if quote and quote[2]>='15:00' else ''
    for name,v,i in core_points(text):
        add(name,v,close if name=='快照股价' else end,CORE[name],f'正文第 {i} 行')
    if quote and close:add('快照股价',quote[3],close,'元','行情附件')
    elif not quote:
        price=re.search(r'行情基准[：:]\s*(\d{4})年(\d{1,2})月(\d{1,2})日收盘价\s*('+N+r')元',text.replace('**',''))
        if price:add('快照股价',price[4],str(date(*map(int,price.groups()[:3]))),'元','正文收盘价')
    if end:
        snap=snapshot[period.end():].split('同报告期核对')[0]
        for pattern,key,unit in [('营收','本期营收','亿元'),('归母','本期归母净利润','亿元'),('经营现金流','经营现金流净额','亿元'),('基本 EPS','基本 EPS','元')]:
            m=re.search(r'(?:^|[\n，])'+pattern+r'\s+('+N+r')\s*'+unit[0],snap)
            if m and not any(x[0]==key for x in result):add(key,m[1],end,unit,'财务附件')
    # Explicit cumulative table columns, never the stand-alone third quarter.
    lines=text.replace('**','').splitlines()
    for i,line in enumerate(lines):
        if '前三季度' not in line or '|' not in line:continue
        for col,head in enumerate(line.strip().strip('|').split('|')):
            m=re.fullmatch(r'\s*(\d{4})年前三季度\s*',head)
            if not m or not col:continue
            day=m[1]+'-09-30'
            for j,entry in enumerate(lines[i+2:i+24],i+3):
                if '|' not in entry:break
                cells=[v.strip() for v in entry.strip().strip('|').split('|')]
                if len(cells)<=col:continue
                key={'归母净利润':'本期归母净利润','基本EPS':'基本 EPS','营业总收入':'本期营收'}.get(cells[0],cells[0])
                if key not in FIELDS:continue
                unit='元' if key=='基本 EPS' else '亿元'
                v=re.fullmatch('('+N+r')\s*'+unit,cells[col])
                if v:add(key,v[1],day,unit,f'正文第 {j} 行')
    if r.get('year') and not r.get('skill'):
        day=str(r['year'])+'-12-31'
        for key,raw in [('本期营收','营业总收入'),('本期归母净利润','归母净利润'),('经营现金流净额','经营现金流净额')]:
            m=re.search(raw+r'\s+('+N+r')\s*亿元',text)
            if m:add(key,m[1],day,'亿元','年度正文')
    pe=re.search(r'东方财富 ('+DAY+r') · 滚动 PE（TTM）('+N+r') 倍',snapshot)
    if pe:add('滚动 PE',pe[2],pe[1],'倍','估值附件')
    if close:
        pb=re.search(r'，PB ('+N+r') 倍',snapshot.splitlines()[1])
        if pb:add('市净率 PB',pb[1],close,'倍','行情附件')
    return result,bool(quote and not close)

def review(r,center):
    parts=r['parts']
    deep=bool(r.get('quality') and r.get('ledger'))
    team=r.get('skill')=='investment-team'
    text=parts[0][1] if r.get('skill') else '\n'.join(p[1] for p in parts)
    code=stock_code(r,text)
    snap=next((v for k,v in parts if k=='公开行情及财务数据' or k.endswith(' · 行情与财务数据')),'')
    calc=next((v for k,v in parts if k=='精确验算'),'')
    usage=r.get('usage') or {}
    ok={x.get('key') for x in r.get('ledger',[]) if x.get('ok')}
    roles=sum('role'+str(i) in ok for i in range(4))
    source=bool(usage.get('searches') and any(k.startswith('S1 公告') and v.strip() for k,v in parts))
    stages=['研究已完成' if 'final' in ok and (not team or roles==4) else '已存稿 · 阶段待查',
            '联网成功' if source else '联网待核']
    if team:stages.append(f'四角色 {roles}/4')
    if not deep:
        stages=['已生成']
        if r.get('engine')=='Codex':
            if isinstance(r.get('web'),bool):stages.append('已允许联网' if r['web'] else '未开启联网')
            if isinstance(r.get('attach'),bool):stages.append('已附加数据' if snap else '未附加数据')
    items,intraday=claims(r,text,snap)
    cutoff=r.get('created','')[:10]
    days={day for key,_,day,_,_ in items if key in FIELDS and day<=cutoff}
    val_keys={'滚动 PE':'pe_ttm','市净率 PB':'pb'}
    ratios=local_rows(center,code,'fundamental',{day for key,_,day,_,_ in items if key in val_keys and day<=cutoff})
    multi=re.search(r'5 年累计自由现金流：('+N+r')\s*亿元',text) if r.get('year') and not r.get('skill') else None
    if multi:days.update(str(y)+'-12-31' for y in range(int(r['year'])-4,int(r['year'])+1))
    fs=local_rows(center,code,'fs',days)
    closes=local_rows(center,code,'candlestick',{day for key,_,day,_,_ in items if key=='快照股价' and day<=cutoff})
    rows=[]
    for key,value,day,unit,origin in items:
        actual=None
        note=''
        if key=='快照股价':
            v=closes.get(day,{}).get('close')
            src='理杏仁 · 不复权收盘价'
            if isinstance(v,(D,int,float)) and v>0:actual=D(str(v))
        elif key in val_keys:
            src='理杏仁 · '+val_keys[key]
            v=ratios.get(day,{}).get(val_keys[key])
            if isinstance(v,(D,int,float)):actual=D(str(v))
            if actual is not None and abs(value-actual)>D('0.5').scaleb(value.as_tuple().exponent):
                note='请核对两家数据源的利润、净资产或股本口径。'
        else:
            field=FIELDS[key]
            src='理杏仁 · '+field
            record=fs.get(day,{})
            if record.get('reportDate','')[:10]>cutoff:
                note='本地财报披露时间晚于研报'
            else:actual=field_value(record,field)
            if not record and key in CORE:
                # Recheck a separately printed pair of source values, not a pre-existing pass flag.
                m=re.search(r'(?m)^'+re.escape(day)+' '+key+r'：('+N+r') 亿元（新浪 ('+N+r')）',calc)
                if m and r.get('checks',{}).get(key+'双源'):
                    a,b=decimal(m[1]),decimal(m[2])
                    if a==b:
                        src='存档 · 东方财富与新浪'
                        actual=a
                        note='未取得理杏仁同日财报，改用存档双源核对。'
        rows.append(check(key,value,day,unit,src,actual,origin,note))
    if multi:
        flows=[]
        for day in sorted(days):
            rec=fs.get(day,{})
            a,b=(field_value(rec,k) for k in ('cfs.ncffoa','cfs.cpfpfiaolta'))
            if a is not None and b is not None and rec.get('reportDate','')[:10]<=cutoff:flows.append(a-b)
        rows.append(check('5 年累计自由现金流',decimal(multi[1]),str(r['year']-4)+'–'+str(r['year']),'亿元',
                          '理杏仁 · 经营现金流减购建长期资产支出',sum(flows) if len(flows)==5 else None,'年度正文'))
    notes=[]
    levels=bands(text) if team else []
    for gap in r.get('gaps',[]):
        if gap in ('三档价格区间未齐','数值抽检 REVIEW'):continue
        if gap=='乐观情景容量未通过验算':
            gap='缺少足够的市场规模、份额、净利率或每股盈利依据，无法验证乐观情景。' if '未经市场容量验证' in calc else '乐观情景未通过容量验算，请查看精确验算。'
        elif gap in ('PE复核','PB复核'):
            key=gap[:2]
            line=next((x for x in calc.splitlines() if x.startswith(key+'：') or x.startswith(key+' 分母')),'')
            gap=key+' 待复核。'+line
        elif gap=='公告日期待核':gap='最新公告的检索结果缺少可确认日期。'
        notes.append(gap)
    if any(x['status']=='pending' for x in rows) and '银行' in r.get('name',''):
        notes.append('本地银行专用财报或估值数据尚未覆盖全部可比项目，请对照原始披露。')
    if intraday or (not r.get('skill') and '行情时间' in text):notes.append('盘中报价未与日收盘价比较。')
    if deep and not any(row['label']=='快照股价' for row in rows) and not intraday:notes.append('未能确定行情时点。')
    if deep and any(not any(x['label']==key and x['origin'].startswith('正文') for x in rows) for key in CORE):
        notes.append('正文未完整列出可直接核对的本期营收、归母净利润和收盘股价。')
    if r.get('quality')=='抽检打回':notes.append('原始抽检有失败记录，仍需核对原文。')
    if not rows:notes.append('未提取到具备日期和单位的可比指标。')
    if deep and '数值抽检 REVIEW' in r.get('gaps',[]):
        archive='生成时抽检仍有待核项。本次只复核下列明确指标，未覆盖全文，原抽检记录仍保留在报告中。'
    else:archive='本次仅核对列出的同口径数据，未覆盖全文。'
    return dict(valuationCode=code if team else '',stages=stages,deep=deep,rows=rows,notes=list(dict.fromkeys(notes)),levels=levels,scope=archive,
                cost=usage.get('estimated'),budget=usage.get('budget'),uncertain=usage.get('uncertain',0),
                searches=usage.get('searches'),filing=usage.get('filingSource',''),original=r.get('quality'),
                checked=datetime.now().strftime('%Y-%m-%d %H:%M:%S'))

def batch(db,center,ids):
    keys=list(dict.fromkeys(ids.split(',')))
    if not 1<=len(keys)<=25 or not all(re.fullmatch('[a-f0-9]{24}',i) for i in keys):return {}
    results={}
    for ident,raw in db('select id,data from reports where id in ('+','.join('?' for _ in keys)+')',keys,many=True):
        try:results[ident]=review(json.loads(raw,parse_float=D),center)
        except Exception:results[ident]={'error':'本地复核暂不可用，原研报仍可阅读。'}
    return results
