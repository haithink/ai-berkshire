"""AI Berkshire desktop web workspace. Windows/Python 3.12; loopback only."""
import base64, json, os, secrets, sqlite3, subprocess, sys, threading, time, webbrowser
import socket
from contextlib import closing
from datetime import datetime
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
import research as R
import portfolio as P
from research import Issue
from skill_service import Library
from data_center import center
from backtest_service import BacktestService
from booklab.bridge import books as booklab
from paper_service import paper
import service_host as host
import logging
from logging.handlers import RotatingFileHandler
HOST='127.0.0.1'; PORT=18761; ADDRESS=f'{HOST}:{PORT}'; SITE='http://'+ADDRESS
DB=ROOT/'workspace.sqlite3'; KEY=secrets.token_urlsafe(28)
PENDING={}; lock=threading.Lock(); paid=threading.Lock(); market=threading.BoundedSemaphore(4)
MANAGED='--managed' in sys.argv
STARTED=datetime.now().strftime('%Y-%m-%d %H:%M:%S')
INSTANCE=secrets.token_hex(8)
post_lock=threading.Lock()
posting=0
draining=False
disk_wait=False
events=logging.getLogger('berkshire.server')

def enable_events():
    host.RUNTIME.mkdir(parents=True,exist_ok=True)
    output=RotatingFileHandler(host.RUNTIME/'server.log',maxBytes=1024*1024,backupCount=3,encoding='utf-8')
    output.setFormatter(logging.Formatter('%(asctime)s %(message)s',datefmt='%Y-%m-%d %H:%M:%S'))
    events.setLevel(logging.INFO)
    events.addHandler(output)
    # Log file/line and exception class only, never request data, keys or full exception text.
    def failure(kind,value,tb):
        while tb and tb.tb_next:tb=tb.tb_next
        events.error('异常 %s %s:%s',kind.__name__,Path(tb.tb_frame.f_code.co_filename).name if tb else '?',tb.tb_lineno if tb else 0)
    sys.excepthook=failure
    threading.excepthook=lambda err:failure(err.exc_type,err.exc_value,err.exc_traceback)

def runtime_status():
    return dict(managed=MANAGED,started=STARTED,instance=INSTANCE,pid=os.getpid(),
                supervised=MANAGED and host.heartbeat(),active=center.active,
                pendingStop=host.stop_request() if MANAGED else '',diskWait=disk_wait)
DS=Path.home()/'.codex/skills/deepseek-delegate/scripts/deepseek.ps1'

def dumps(v): return json.dumps(v,default=float,allow_nan=False,ensure_ascii=False)
def db(sql,args=(),many=False):
    with closing(sqlite3.connect(DB,timeout=5)) as con:
        k=con.execute(sql,args); rows=k.fetchall() if many else k.fetchone(); con.commit(); return rows

def init():
    db('create table if not exists cache(code text primary key, stamp real, data text)')
    db('create table if not exists reports(id text primary key, created text, code text, name text, mode text, engine text, data text)')

def snapshot(code,refresh=False):
    if not R.CODE.fullmatch(code): raise Issue('仅支持沪深北 A 股六位代码。')
    old=db('select stamp,data from cache where code=?',(code,))
    if old and not refresh and time.time()-old[0]<90:
        cached=json.loads(old[1],parse_float=Decimal)
        if cached.get('dataPolicy')==R.DATA_POLICY:return cached
    with market:
        try: obj=R.fetch(code)
        except Issue:
            if not old: raise
            obj=json.loads(old[1],parse_float=Decimal); obj['cached']=True; return obj
    if old and not obj['rows']:
        prev=json.loads(old[1],parse_float=Decimal)
        if prev['rows']:
            for k in ['rows','checks','org']: obj[k]=prev[k]
            obj['annualCached']=prev.get('annualCached',prev['fetched'])
    db('insert or replace into cache values(?,?,?)',(code,time.time(),dumps(obj)))
    return obj

def delegate(task,send=False,limit=900):
    if not DS.is_file(): raise Issue('找不到已安装的 DeepSeek 助手。请使用本地分析。')
    ps=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    args=[str(ps),'-NoLogo','-NonInteractive','-NoProfile','-File',str(ROOT/'bridge.ps1'),'-Limit',str(limit)]+(['-Send'] if send else [])
    try:
        p=subprocess.run(args,input=base64.b64encode(task.encode())+b'\n',capture_output=True,timeout=75,creationflags=subprocess.CREATE_NO_WINDOW)
        if p.returncode: raise ValueError()
        result=json.loads(p.stdout.decode('utf-8-sig'))
    except (ValueError,OSError,subprocess.TimeoutExpired):
        raise Issue('DeepSeek 未返回有效结果，可能已计费，未重试。可切换为本地分析。' if send else '未能生成请求预览，未发起付费调用。请检查本机 DeepSeek 助手。')
    if send and result.get('finish_reason')!='stop': raise Issue('模型输出未完成，未重试，可能已计费。')
    return result

def make_report(s,mode,ai=None):
    ident=secrets.token_hex(12); created=datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    engine='DeepSeek' if ai else '本地分析'; parts=R.sections(s,mode)
    report=dict(id=ident,created=created,code=s['code'],name=s['name'],mode=R.MODES[mode],engine=engine,year=s['rows'][0]['year'],fetched=s['fetched'],parts=parts,market=s['market'],cached=s.get('cached',False),annualCached=s.get('annualCached'))
    report['annualSource']=s.get('annualSource','东方财富')
    if ai:
        parts.insert(0,['DeepSeek 解读 · 待核验',ai['draft']]); report['usage']={k:ai[k] for k in ('model','prompt_tokens','completion_tokens','total_tokens')}
    db('insert into reports values (?,?,?,?,?,?,?)',(ident,created,s['code'],s['name'],report['mode'],engine,dumps(report)))
    return report

skills=Library(db,snapshot,delegate,paid)
backtests=BacktestService(center)
from market_service import Market
market_research=Market(center,snapshot,lambda:P.portfolio(db))

def post(path,b):
    if path=='/api/booklab/run':
        try:return booklab.start(b)
        except (OSError,ValueError) as exc:raise Issue('无法启动本地回测，请检查参数、磁盘或已有任务。') from None
    if path=='/api/market/action':return market_research.control(b)
    if path=='/api/model-settings':
        import model_settings as providers
        from deep_research import official_profile
        if not isinstance(b,dict):raise Issue('配置参数错误。')
        if b.get('action')=='status':return providers.status(official_profile())
        if not paid.acquire(False):raise Issue('有模型任务正在运行或配置窗口已打开，请稍后再试。')
        try:return providers.test_connection(b,official_profile()) if b.get('action')=='test' else providers.change(b,official_profile())
        finally:paid.release()
    if path in ('/api/backtest/script','/api/backtest/cancel'):
        try:return backtests.save_script(b) if path.endswith('/script') else backtests.cancel(b.get('id'))
        except (ValueError,RuntimeError) as exc:raise Issue(str(exc)) from None
    if path=='/api/backtest/run':
        try:return backtests.start(b)
        except (ValueError,RuntimeError) as exc:raise Issue(str(exc)) from None
    if path=='/api/data/action':return center.action(b)
    if path.startswith('/api/skills/'):return skills.post(path,b)
    if path=='/api/remove':
        db('delete from reports where id=?',(b['id'],)); return {'ok':True}
    if path=='/api/confirm':
        if not paid.acquire(False): raise Issue('已有模型请求正在处理。')
        try:
            with lock: item=PENDING.pop(b.get('ticket',''),None)
            if not item or item[0]<time.time(): raise Issue('预览已过期或已使用，请重新生成预览。')
            _,s,mode,task=item
            return make_report(s,mode,delegate(task,True))
        finally: paid.release()
    if path!='/api/generate' or b.get('mode') not in R.MODES: raise Issue('无效的分析模式。')
    record=db('select data from cache where code=?',(b['code'],))
    if not record: raise Issue('请先查询股票。')
    s=json.loads(record[0],parse_float=Decimal); mode=b['mode']
    if b.get('fetched')!=s['fetched']: raise Issue('行情已在其他窗口更新，请刷新后重试。')
    if not s['rows']: raise Issue('未取得年报，暂时无法分析。')
    if b.get('cached'): s['cached']=True
    if b.get('engine')=='local': return make_report(s,mode)
    if b.get('engine')!='deepseek': raise Issue('无效的分析引擎。')
    task=R.task(s,mode); preview=delegate(task); ticket=secrets.token_urlsafe(24)
    with lock:
        for k in list(PENDING):
            if PENDING[k][0]<time.time(): PENDING.pop(k)
        if len(PENDING)>32: PENDING.pop(next(iter(PENDING)))
        PENDING[ticket]=(time.time()+300,s,mode,task)
    return dict(ticket=ticket,preview=preview)

def get(path,query):
    if path=='/api/paper/status':return paper.status()
    if path=='/api/opportunities':
        from opportunities import snapshot as candidates
        return candidates(query.get('refresh')=='1')
    if path=='/api/booklab/status':return booklab.status()
    if path=='/api/market/status':return market_research.status()
    if path=='/api/market/list':return market_research.listing()
    if path=='/api/market/detail':return market_research.detail(query.get('code',''),query.get('version'))
    if path.startswith('/api/backtest/'):
        try:
            if path=='/api/backtest/config':return backtests.config()
            if path=='/api/backtest/status':return backtests.status(query.get('id',''))
            if path=='/api/backtest/result':return backtests.result(query.get('id',''))
            if path=='/api/backtest/history':return backtests.history()
            if path=='/api/backtest/scripts':return backtests.list_scripts()
            if path=='/api/backtest/script':return backtests.get_script(query.get('id',''))
        except (ValueError,RuntimeError) as exc:raise Issue(str(exc)) from None
        raise Issue('回测请求无效。')
    if path in ('/api/valuations','/api/portfolio/valued'):
        import valuation
        try: holdings=P.portfolio(db)
        except Issue:
            if path=='/api/portfolio/valued':raise
            holdings={}
        if path=='/api/valuations':
            return valuation.batch(center,query.get('codes',''),holdings)
        codes=[p['code'] for p in holdings['positions'] if p['category']=='A 股个股']
        values={}
        for i in range(0,len(codes),60):
            values.update(valuation.batch(center,','.join(codes[i:i+60]),holdings))
        for p in holdings['positions']:
            if p['category']=='A 股个股':p['valuation']=values.get(p['code'])
        return holdings
    if path=='/api/data/status':return dict(center.status(),service=runtime_status())
    if path=='/api/data/recovery':return center.recovery_details(query)
    if path=='/api/data/query':return center.query(query)
    if path=='/api/portfolio': return P.portfolio(db)
    if path=='/api/portfolio/excerpt': return P.excerpt(db, query.get('id',''))
    if path=='/api/skills' or path.startswith('/api/skills/'):return skills.get(path,query)
    if path=='/api/init': return dict(key=KEY,ds=DS.is_file(),modes=R.MODES,instance=INSTANCE)
    if path=='/api/stock': return snapshot(query.get('code',''),query.get('force')=='1')
    if path=='/api/find': return R.search(query.get('q',''))
    if path=='/api/reviews':
        from report_review import batch
        return batch(db,center,query.get('ids',''))
    if path=='/api/history':
        # Only expose saved options, not report bodies. Missing flags are not 'off'.
        rows=db('''select id,created,code,name,mode,engine,
                   case when json_valid(data) then json_type(data,'$.web') end,
                   case when json_valid(data) then json_type(data,'$.attach') end,
                   case when json_valid(data) then json_extract(data,'$.quality') end
                   from reports order by created desc,rowid desc''',many=True)
        flags={'true':True,'false':False}
        return [dict(id=i,created=t,code=c,name=n,mode=m,engine=e,
                     web=flags.get(web),attach=flags.get(attach),quality=quality)
                for i,t,c,n,m,e,web,attach,quality in rows]
    if path=='/api/report':
        row=db('select data from reports where id=?',(query.get('id',''),))
        if not row: raise Issue('没有找到该报告。')
        return json.loads(row[0])
    raise Issue('请求无效。')

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def reply(self,data,status=200,ctype='application/json; charset=utf-8'):
        payload=data if isinstance(data,bytes) else dumps(data).encode()
        self.send_response(status);self.send_header('Content-Type',ctype);self.send_header('Cache-Control','no-store')
        self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Length',str(len(payload)));self.end_headers();self.wfile.write(payload)
    def route(self):
        global posting
        if self.headers.get('Host')!=ADDRESS or self.headers.get('Sec-Fetch-Site','none') not in ('none','same-origin'):
            return self.reply({'error':'仅限本机工作台使用。'},403)
        parts=urlsplit(self.path); path=parts.path
        if self.command=='POST':
            if self.headers.get('Origin')!=SITE or self.headers.get('X-Workspace')!=KEY or self.headers.get_content_type()!='application/json': return self.reply({},403)
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=(420000 if path=='/api/skills/prepare' else 400000 if path in ('/api/backtest/run','/api/backtest/script') else 4096): raise Issue('参数错误。')
            body=json.loads(self.rfile.read(n))
            with post_lock:
                if draining:return self.reply({'error':'服务正在保存断点，请稍后重新打开。'},503)
                posting+=1
            try:return self.reply(post(path,body))
            finally:
                with post_lock:posting-=1
        if path=='/api/paper/export':return self.reply(paper.export(),200,'text/csv; charset=utf-8')
        files={'/paper.js':('paper.js','application/javascript'),'/paper.css':('paper.css','text/css'),'/opportunities.js':('opportunities.js','application/javascript'),'/opportunities.css':('opportunities.css','text/css'),'/skills.js':('skills.js','application/javascript'),'/skills.css':('skills.css','text/css'),'/':('index.html','text/html'),'/app.js':('app.js','application/javascript'),'/style.css':('style.css','text/css'),'/brand.svg':('brand.svg','image/svg+xml')}
        files.update({'/market.js':('market.js','application/javascript'),'/market.css':('market.css','text/css'),'/settings.js':('settings.js','application/javascript'),'/settings.css':('settings.css','text/css'),'/valuation.js':('valuation.js','application/javascript'),'/valuation.css':('valuation.css','text/css'),
                      '/script_editor.js':('script_editor.js','application/javascript'),'/script_view.js':('script_view.js','application/javascript'),
                      '/backtest.js':('backtest.js','application/javascript'),'/backtest.css':('backtest.css','text/css'),
                      '/backtest_form.js':('backtest_form.js','application/javascript'),'/backtest_view.js':('backtest_view.js','application/javascript'),
                      '/data.js':('data.js','application/javascript'),'/data.css':('data.css','text/css'),'/deep.js':('deep.js','application/javascript'),'/portfolio.js':('portfolio.js','application/javascript'),
                      '/portfolio.css':('portfolio.css','text/css'),
                      '/review/603556-20261217':('review-603556-20261217.html','text/html')})
        if path=='/booklab' or path.startswith('/booklab/'):
            try:data,typ=booklab.serve(path,{k:v[0] for k,v in parse_qs(parts.query).items()})
            except (OSError,ValueError):raise Issue('找不到本地回测报告。') from None
            return self.reply(data,200,typ)
        if path in files:
            file,typ=files[path]; return self.reply((ROOT/file).read_bytes(),200,typ+'; charset=utf-8')
        if path=='/health': return self.reply(dict(app=host.APP,skills=24,**runtime_status()))
        return self.reply(get(path,{k:v[0] for k,v in parse_qs(parts.query).items()}))
    def do_GET(self):
        try: self.route()
        except Issue as e: self.reply({'error':str(e)},400)
        except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError): pass
        except Exception as e:
            print(type(e).__name__,file=sys.stderr)
            self.reply({'error':'处理失败，请检查网络、数据源或本地服务。未自动重试。'},500)
    do_POST=do_GET

class StopRequested(Exception):pass

def restore_downloads():
    global disk_wait
    try:
        center.check()
        disk_wait=False
    except (Issue,OSError):
        if not disk_wait:events.warning('主库未就绪，30 秒后复查')
        disk_wait=True
        return
    center.restore_queue()
    events.info('检查续传队列，活动任务 %s，后续 %s 项',center.active,len(center.chain))

def safe_to_stop():
    global draining
    with post_lock:
        if (paper.thread and paper.thread.is_alive()) or posting or booklab.status()['busy'] or paid.locked() or center.active=='backup' or backtests.active is not None:return False
        with skills.lock:
            if any(j.get('status')=='running' for j in skills.jobs.values()):return False
        draining=True
        return True

class LocalServer(ThreadingHTTPServer):
    request_queue_size=64
    allow_reuse_address=False
    def server_bind(self):
        if hasattr(socket,'SO_EXCLUSIVEADDRUSE'):
            self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        super().server_bind()

    def service_actions(self):
        super().service_actions()
        if not MANAGED:return
        now=time.time()
        if now-self.checked<2 and now>=self.checked:return
        gap=now-self.checked
        self.checked=now
        center.backup_sync.tick()
        if gap>45:events.info('检测到 %.0f 秒调度间隔，复查队列，活动任务 %s',gap,center.active)
        if host.stop_request():
            if safe_to_stop():raise StopRequested
            return
        # Only the process that successfully bound the production loopback port owns this scheduler.
        if getattr(self,'market_owner',False):
            try:paper.tick()
            except (OSError,sqlite3.Error):pass
            try:market_research.tick()
            except (Issue,OSError,sqlite3.Error):pass
        # A sleeping machine can wake before its data volume becomes available.
        if gap>45 or (disk_wait and now-self.last_restore>=30):
            self.last_restore=now
            if center.active is None:restore_downloads()

if __name__=='__main__':
    launch='--open' in sys.argv
    try: server=LocalServer((HOST,PORT),Handler)
    except OSError:
        import urllib.request
        if launch and json.load(urllib.request.urlopen(SITE+'/health',timeout=3)).get('app')=='berkshire-local-v1': webbrowser.open(SITE);sys.exit(0)
        raise
    try:
        # Bind before touching the databases. A second launch must leave active work alone.
        if MANAGED:
            enable_events()
            events.info('服务启动 pid=%s',os.getpid())
        init()
        skills.restore()
        print('AI Berkshire | '+SITE+' | Ctrl+C to stop',flush=True)
        if not (MANAGED and host.stop_request()):restore_downloads()
        server.market_owner=True
        server.checked=server.last_restore=time.time()
        if launch: threading.Timer(.35,webbrowser.open,args=(SITE,)).start()
        server.serve_forever()
    except (KeyboardInterrupt,StopRequested):
        events.info('收到 %s，等待下载写入并保存断点',host.stop_request() or 'Ctrl+C')
        paper.shutdown()
        market_research.shutdown()
        center.backup_sync.shutdown(timeout=5)
        center.shutdown()
        events.info('下载已停止，退出服务')
    finally: server.server_close()
