"""Explicitly authorized recovery runs and auditable completion with missing data."""
import json
import re
from datetime import date,timedelta
import lxr_api as api
import lxr_expand as expand
from research import Issue

SCHEMA="""
create table if not exists recovery_jobs(job integer primary key,stamp text not null);
create table if not exists download_notes(job integer,note text,details text,stamp text,
    primary key(job,note));
create table if not exists closed_batches(job integer,seq integer,reason text,stamp text,
    primary key(job,seq));
"""

def note(db,job,label,details):
    db.execute('insert or ignore into download_notes values(?,?,?,?)',
               (job,label,json.dumps(details,ensure_ascii=False),api.now()))

def prepare(db,job):
    j=db.execute('select * from jobs where id=?',(job,)).fetchone()
    if j['kind'] in expand.PLAN:
        for form,metrics in expand.PLAN[j['kind']].items():
            missing=[m for m in metrics if m.startswith('dyr.') and m.endswith('.maxpv')]
            if missing:
                note(db,job,'不支持的指标 · '+form,dict(fields=missing,
                     reason='接口验证明确拒绝股息率对应价格指标，保留其他指标下载。'))
    if j['kind'] in ('price-fc','price-lxr'):
        note(db,job,'复权基准日修复',dict(original=j['hi'],
             corrected=str(date.fromisoformat(j['hi'])+timedelta(days=1)),
             reason='接口拒绝基准日等于结束日，验证后一日可成功返回。下载结束日保持原值。'))
    if j['kind'] not in expand.PLAN or not j['kind'].startswith('value-'):return
    rows=db.execute("""select p.seq,p.code,p.lo,p.hi,g.msg from parts p join batch_gaps g using(job,seq)
                        where p.job=? and p.state='todo'""",(job,)).fetchall()
    for p in rows:
        m=re.search(r'返回区间外日期 ([0-9-]{10})',p['msg'])
        if not m:continue
        day=m[1]
        if date.fromisoformat(p['lo'])-date.fromisoformat(day)!=timedelta(days=1) or day<j['lo']:continue
        note(db,job,'历史起始日修复 · '+str(p['seq']),dict(code=p['code'],original=p['lo'],
             corrected=day,end=p['hi'],error=p['msg'],reason='扩展一日重新获取并校验，不丢弃原始返回行。'))
        db.execute('update parts set lo=? where job=? and seq=?',(day,job,p['seq']))

def finish(db,job,reason):
    """Retain real successful counts. Archive missing parts without inventing any rows."""
    j=db.execute('select * from jobs where id=?',(job,)).fetchone()
    if not j or j['state']=='cancelled':raise Issue('任务不存在或已取消。')
    note(db,job,'缺口处理前状态',dict(j))
    db.execute("""insert or ignore into closed_batches
        select p.job,p.seq,coalesce(g.msg,?),? from parts p
        left join batch_gaps g on g.job=p.job and g.seq=p.seq
        where p.job=? and p.state='todo'""",(reason,api.now(),job))
    db.execute("update parts set state='waived' where job=? and state='todo'",(job,))
    count=db.execute('select count(*) from closed_batches where job=?',(job,)).fetchone()[0]
    msg=f"已完成。实际下载 {j['completed']} / {j['total']} 批，已记录未获取 {count} 批。"
    db.execute("update jobs set state='done',msg=? where id=?",(msg if count else '',job))
    db.execute('delete from recovery_jobs where job=?',(job,))
    return msg if count else ''

def details(db,job,offset):
    return dict(notes=[dict(x) for x in db.execute(
        'select note,details,stamp from download_notes where job=? order by stamp,note',(job,))],
        rows=[dict(x) for x in db.execute("""select p.seq,p.code,p.lo,p.hi,
          c.reason,c.stamp,q.title,q.url from closed_batches c join parts p using(job,seq)
          left join pdf_queue q using(job,seq) where c.job=? order by p.seq limit 31 offset ?""",
          (job,offset))])

def summary(db,job):
    return dict(closedGaps=db.execute('select count(*) from closed_batches where job=?',(job,)).fetchone()[0],
                notes=db.execute('select count(*) from download_notes where job=?',(job,)).fetchone()[0],
                missingFields=db.execute("""select count(distinct f.value) from download_notes n,
                    json_each(n.details,'$.fields') f
                    where n.job=? and n.note like '不支持的指标%'""",(job,)).fetchone()[0])

def export(folder):
    """Write a human-readable audit and complete machine-readable batch records."""
    import sqlite3
    db=sqlite3.connect('file:'+str(folder/'index.sqlite3').replace('\\','/')+'?mode=ro',uri=True)
    db.row_factory=sqlite3.Row
    try:
        jobs=[dict(x) for x in db.execute("""select j.* from jobs j
            where exists(select 1 from download_notes n where n.job=j.id) order by j.id""")]
        for j in jobs:
            j.update(summary(db,j['id']))
            j['notes']=[dict(x) for x in db.execute(
                'select note,details,stamp from download_notes where job=? order by stamp,note',(j['id'],))]
            for n in j['notes']:n['details']=json.loads(n['details'])
        gaps=[dict(x) for x in db.execute("""select c.job,p.seq,p.code,p.lo,p.hi,c.reason,c.stamp,
            q.title,q.url from closed_batches c join parts p using(job,seq)
            left join pdf_queue q using(job,seq) order by c.job,p.seq""")]
    finally:db.close()
    stamp=api.now()
    report=dict(updated=stamp,jobs=jobs,missingBatches=gaps)
    dest=folder.parent/'Logs'/'DownloadRecovery'
    dest.mkdir(parents=True,exist_ok=True)
    lines=['# 数据下载处理记录','',f'更新于 {stamp}','',
           '已完成表示下载任务已经结束。实际成功批次按原值保留，未获取的批次和指标另行记录。',
           '后台补拉任务的状态会在每项结束时更新。实时进度以数据中心为准。','',
           '| 任务 | 数据类型 | 状态 | 实际成功 | 计划批次 | 留档缺口 | 缺失指标 |',
           '| --- | --- | --- | --- | --- | --- | --- |']
    states=dict(done='已完成',running='下载中',paused='已暂停',failed='待处理',queued='等待执行')
    for j in jobs:
        lines.append(f"| {j['id']} | {expand.ALL.get(j['kind'],j['kind'])} | {states.get(j['state'],j['state'])} | {j['completed']} | {j['total']} | {j['closedGaps']} | {j['missingFields']} |")
    fence=chr(96)*3
    for j in jobs:
        lines+=['',f"## 任务 {j['id']} · {expand.ALL.get(j['kind'],j['kind'])}",'']
        for n in j['notes']:
            if n['note'] in ('恢复前状态','缺口处理前状态','本次缺口处理授权'):continue
            lines += [n['note'],'',fence+'json',json.dumps(n['details'],ensure_ascii=False,indent=2),fence,'']
        for g in (x for x in gaps if x['job']==j['id']):
            lines += [f"- 批次 {g['seq']+1}，证券 {g['code']}，{g['lo']} 至 {g['hi']}。{g['reason']}"]
            if g.get('title'):lines += [f"  {g['title']}，原链接 {g['url']}"]
    for name,text in [('处理记录.md','\n'.join(lines)+'\n'),
                      ('处理记录.json',json.dumps(report,ensure_ascii=False,indent=2))]:
        path=dest/name
        pending=path.with_suffix(path.suffix+'.pending')
        pending.write_text(text,encoding='utf8')
        pending.replace(path)
    return dest
