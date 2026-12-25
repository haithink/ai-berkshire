"""All paid calls for the market module pass through a persistent, pre-funded ledger."""
from contextlib import contextmanager
import sqlite3,threading,time,json,hashlib
from datetime import datetime,timedelta
from pathlib import Path
from decimal import Decimal
from research import Issue
import model_settings as model
import deep_research as deep
from market_facts import HOME,encode
CAP=500_000_000
TRIAL=5_000_000
RATE_LIMIT_SECONDS=120
DB=HOME/'research.sqlite3'
def now():return datetime.now(model.BJT)
def stamp():return now().isoformat(timespec='seconds')
def allowed(t=None):
    t=t or now()
    return model.period(t)=='off' and model.period(t+timedelta(seconds=60))=='off'
class Wait(Issue):pass
class Block(Wait):pass
class Missing(Issue):pass
@contextmanager
def conn(path=DB):
    db=sqlite3.connect(path,timeout=35)
    db.row_factory=sqlite3.Row
    try:
        with db:yield db
    finally:db.close()
def get(db,k,default=None):
    r=db.execute('select value from settings where key=?',(k,)).fetchone()
    return json.loads(r[0]) if r else default
def put(db,k,v):db.execute('insert or replace into settings values(?,?)',(k,encode(v)))
def transient(reason):
    return any(x in (reason or '') for x in ('（12）','超时','连接失败','连接中断','连接异常','网络异常','（408）','（500）','（502）','（503）','（504）'))

def cooldown(db,reason,op='chat'):
    # Called under the ledger write lock. One deadline per burst, even for 16 concurrent failures.
    current=time.time()
    limited='429' in reason
    if not limited and not transient(reason):return
    ops=set(get(db,'probeOps',[]))
    ops.add(op)
    put(db,'probeOps',sorted(ops))
    if get(db,'waitUntil',0)<=current:
        put(db,'waitUntil',current+RATE_LIMIT_SECONDS)
        put(db,'waitCause','429' if limited else 'network')

def setup(path):
    path.parent.mkdir(exist_ok=True,parents=True)
    with conn(path) as db:
        db.execute('pragma journal_mode=wal')
        db.executescript("""
        create table if not exists settings(key text primary key,value text not null);
        create table if not exists ledger(id integer primary key,code,version,stage,phase,op,at,status,reserved integer,cost integer,
            input integer default 0,output integer default 0,elapsed real default 0,detail text default '',response text);
        create index if not exists ledger_total on ledger(status,phase,cost,input,output);
        create index if not exists ledkey on ledger(code,version,stage);
        create table if not exists stocks(code text primary key,active int,summary text,facts text,ord int,updated text);
        create table if not exists briefs(code text,version text,phase text,state text,updated text,packet text,report text,error text,priority int,
            primary key(code,version));
        create index if not exists brstate on briefs(state,priority);
        create table if not exists snapshots(code,day,body,primary key(code,day));
        create table if not exists shortlist(code text primary key,rank int,state text,plan text,report text,error text,updated text);
        """)
        db.execute("update ledger set status='unknown',detail='服务中断，按上限占用' where status='sending'")
        db.execute("update briefs set state='queued' where state='running'")
        db.execute("update shortlist set state='queued' where state='running'")
        if get(db,'probeOps') is None and get(db,'waitCause')=='network':
            # Migrate an existing outage without overriding manual pause or budget/credential stops.
            last=db.execute("select op,at,elapsed,detail from ledger where status='unknown' order by id desc limit 1").fetchone()
            if last and last['at'] and transient(last['detail']) and (get(db,'waitUntil',0)>time.time() or get(db,'block')=='连续六次费用未知，已暂停以保护预算。'):
                put(db,'probeOps',[last['op']])
                due=datetime.fromisoformat(last['at']).timestamp()+(last['elapsed'] or 0)+RATE_LIMIT_SECONDS
                put(db,'waitUntil',min(get(db,'waitUntil'),due))
        if get(db,'waitCause') is None and get(db,'waitUntil',0)>time.time():
            last=db.execute("select at,elapsed,detail from ledger where status='unknown' order by id desc limit 1").fetchone()
            if last and '429' in (last['detail'] or '') and last['at']:
                due=datetime.fromisoformat(last['at']).timestamp()+(last['elapsed'] or 0)+RATE_LIMIT_SECONDS
                put(db,'waitUntil',min(get(db,'waitUntil'),due))
                put(db,'waitCause','429')
        if get(db,'started') is None:
            put(db,'enabled',False)
            put(db,'started',stamp())
def totals(db):
    a=db.execute("""select coalesce(sum(cost),0),coalesce(sum(case when phase='pilot' then cost else 0 end),0),
      coalesce(sum(case when status in ('sending','unknown') then cost else 0 end),0),
      coalesce(sum(input),0),coalesce(sum(output),0),count(*),sum(status='unknown'),sum(status='sending')
      from ledger indexed by ledger_total""").fetchone()
    return dict(zip(('spent','trial','held','input','output','calls','unknown','sending'),[v or 0 for v in a]))
def identity(raw):
    cfg=raw.get('custom')
    if raw['active']!='custom' or not cfg or not cfg['tools'] or not deep.official_profile():
        raise Block('请启用已配置的第三方模型和官方检索。')
    return dict(revision=raw['revision'],base=cfg['base'],protocol=cfg['protocol'],model=cfg['model'],rates=cfg['rates'],tools=deep.official_profile())
def server_send(raw,identity,op,body):
    if op=='chat':
        cfg=raw['custom']
        data=model.payload(cfg,body)
        if cfg['protocol'].startswith('anthropic'):data['thinking']={'type':'disabled'}
        return model.bridge('market',raw,data)
    return deep.invoke(op,body,identity['tools'],offpeak=True)
def tokens(cfg,response):
    u=response.get('usage') or {}
    if cfg['protocol']=='openai':a,b=u.get('prompt_tokens'),u.get('completion_tokens')
    else:
        a,b=u.get('input_tokens'),u.get('output_tokens')
        for k in ['cache_creation_input_tokens','cache_read_input_tokens']:
            if type(a)==int and type(u.get(k,0))==int and u.get(k,0)>=0:a+=u.get(k,0)
            else:return None
    if type(a)==int and type(b)==int and a>0 and b>=0:return a,b

class Budget:
    def __init__(self,path,stop,send=server_send):
        self.path=path;self.stop=stop;self.send=send
    def call(self,code,version,phase,stage,op,body,attempts=2):
        # Cache only this immutable issuer/version/stage. A successful result survives even a crash before assembly.
        key=(code,version,stage)
        with conn(self.path) as db:
            db.execute('begin immediate')
            prior=db.execute('select * from ledger where code=? and version=? and stage=? order by id desc',key).fetchall()
            for row in prior:
                if row['status']=='ok':return json.loads(row['response'])
                if row['status']=='sending':raise Wait('请求执行中')
            failed=[r for r in prior if r['status']!='unsent' and not
                    (r['status']=='unknown' and transient(r['detail']))]
            if len(failed)>=attempts:raise Missing(failed[0]['detail'] or '已保留断点')
            if self.stop() or not get(db,'enabled') or not allowed():raise Wait('等待空闲时段或恢复运行')
            if get(db,'waitUntil',0)>time.time():raise Wait('自动退避中')
            # Cached results never prove connectivity. Reserve at most one real request while probing.
            probing=get(db,'probeOps',[])
            if probing and db.execute("select 1 from ledger where status='sending' limit 1").fetchone():
                raise Wait('等待单次续研结果')
            raw=model.read();who=identity(raw)
            if who!=get(db,'identity'):raise Block('密钥、平台或费率已变动，请核对设置后继续。')
            if op not in ('chat','search','fetch'):raise Block('未知请求。')
            cfg=raw['custom']
            if op=='chat':
                if body['model']!=cfg['model']:raise Block('模型与固定配置不符')
                # One token per UTF-8 byte plus a large envelope for provider-specific formatting.
                upper=len(encode(model.payload(cfg,body)).encode())+4096
                amount=model.cost(cfg,upper,body['max_tokens'])
            else:amount=deep.TOOL_COST
            sums=totals(db)
            if sums['spent']+amount>CAP or (phase=='pilot' and sums['trial']+amount>TRIAL):
                if sums['sending']:raise Wait('等待在途请求结算')
                raise Block('已达到费用保护线，剩余额度不足以预留下一次请求。')
            seq=db.execute("""insert into ledger(code,version,stage,phase,op,at,status,reserved,cost)
               values(?,?,?,?,?,?,'sending',?,?)""",(*key,phase,op,stamp(),amount,amount)).lastrowid
        state='unknown';reason='';a=b=0;final=amount;out=None;start=time.monotonic()
        try:
            if self.stop() or not allowed():raise model.BeforeSend('当前时段暂停新请求')
            response=self.send(raw,who,op,body)
            if op=='chat':
                count=tokens(cfg,response)
                if not count:raise Block('平台未返回有效用量，已按上限计入，暂停研究。')
                a,b=count
                final=model.cost(cfg,a,b,'off')
                state='invalid'
                if final>amount:raise Block('平台回执超过保守预留，需复核费率。')
                normalized=model.normalize(cfg,response)
                choice=normalized['choices'][0]
                if choice['finish_reason']!='stop' or not (choice['message']['content'] or '').strip():
                    raise Missing('输出被截断或为空，待补研')
                out=dict(choices=[choice],usage=normalized['usage'])
            else:
                out=response
            state='ok'
            return out
        except (deep.LocalConfigError,model.BeforeSend) as e:
            state='unsent';final=0;reason=str(e)
            if '时段' in reason:raise Wait(reason)
            raise Block(reason)
        except (Missing,Block) as e:
            reason=str(e);raise
        except Exception as e:
            reason=str(e)[:140] if isinstance(e,Issue) else '接口格式异常或连接中断'
            if any(k in reason for k in ['（401','（402','（403','（400','（404','（405','密钥','认证失败','余额不足']):raise Block(reason)
            if transient(reason):raise Wait(reason) from None
            raise Missing(reason) from None
        finally:
            with conn(self.path) as db:
                db.execute('begin immediate')
                db.execute('update ledger set status=?,input=?,output=?,cost=?,elapsed=?,detail=?,response=? where id=?',
                    (state,a,b,final,round(time.monotonic()-start,2),reason,encode(out) if state=='ok' else None,seq))
                if state=='unknown':cooldown(db,reason,op)
                elif state=='ok' and op in probing:
                    pending=[v for v in get(db,'probeOps',[]) if v!=op]
                    put(db,'probeOps',pending)
                    if not pending:
                        put(db,'waitUntil',0)
                        put(db,'waitCause','')
