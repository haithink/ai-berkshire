"""Explicit preview/confirm and bounded in-process execution for web skills."""
from datetime import datetime
from pathlib import Path
import json, os, re, secrets, shutil, subprocess, tempfile, threading, time, tomllib
from urllib.parse import urlsplit
from catalog import CAT,source
from workflows import prepare, brief_from_ratios, matched_snapshots, public_parts
from public_finance import resolve
from research import Issue

import deep_research as deep

ROLES={'deep':deep.ENGINE,'deepseek':'DeepSeek','codex':'Codex','local':'本地工作底稿'}

def find_codex():
    # The desktop app's versioned WindowsApps path can disappear while this
    # server is still running. A desktop shortcut may not inherit it at all.
    cli=shutil.which('codex.exe')
    if cli and not Path(cli).is_absolute():cli=None
    if cli and 'windowsapps\\openai.codex_' not in cli.lower():return cli
    ps=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    query=("[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
           "Get-AppxPackage -Name OpenAI.Codex | "
           "Where-Object PackageFamilyName -eq 'OpenAI.Codex_2p2nqsd0c76g0' | "
           "Select-Object -First 1 -ExpandProperty InstallLocation")
    try:
        result=subprocess.run([str(ps),'-NoProfile','-NonInteractive','-Command',query],
                              capture_output=True,timeout=6,creationflags=subprocess.CREATE_NO_WINDOW)
        root=Path(result.stdout.decode('utf-8-sig').strip())
        installed=root/'app/resources/codex.exe'
        if result.returncode==0 and root.is_absolute() and installed.is_file():
            return str(installed)
    except (OSError,ValueError,subprocess.TimeoutExpired):
        pass
    return cli

def launch_issue(exc):
    code=getattr(exc,'winerror',None) or exc.errno
    if isinstance(exc,FileNotFoundError):reason='程序路径已失效，可能正在更新'
    elif isinstance(exc,PermissionError):reason='系统拒绝启动，请检查应用权限'
    else:reason='请检查本机安装及临时目录'
    return Issue(f'Codex CLI 启动失败（系统错误 {code}）：{reason}。未提交模型任务，请重新预览。')

def checked_cli():
    cli=find_codex()
    if not cli:raise Issue('未找到 Codex CLI。请确认 Codex 已安装且更新完成，再刷新页面。未提交模型任务。')
    try:
        p=subprocess.run([cli,'--version'],capture_output=True,timeout=12,creationflags=subprocess.CREATE_NO_WINDOW)
    except OSError as exc:raise launch_issue(exc) from None
    except subprocess.TimeoutExpired:raise Issue('检查 Codex CLI 版本超时。未提交模型任务，请稍后重新预览。')
    if p.returncode:raise Issue(f'Codex CLI 启动检查失败（退出码 {p.returncode}）。请检查安装。未提交模型任务。')
    return cli

def codex_target():
    # Let the CLI load its own provider and credentials. Keep only public routing
    # metadata and MCP identifiers; never pass secrets in arguments or to the UI.
    cfg=Path(os.environ.get('CODEX_HOME') or Path.home()/'.codex')/'config.toml'
    try:
        config=tomllib.loads(cfg.read_text(encoding='utf-8-sig')) if cfg.is_file() else {}
        provider=config.get('model_provider','openai')
        profile=config.get('model_providers',{}).get(provider,{})
        endpoint=profile.get('base_url') or config.get('openai_base_url','')
        host=urlsplit(endpoint).hostname if endpoint else None
        custom=provider!='openai' or bool(host and host!='api.openai.com')
        label=('自定义服务 · '+(host or '本机配置')) if custom else 'OpenAI 默认服务'
        model=config.get('model') or '默认模型'
        servers=tuple(config.get('mcp_servers',{}))
        if not all(re.fullmatch(r'[A-Za-z0-9_-]+',x) for x in servers):raise ValueError()
        return dict(label=label,model=model,custom=custom,servers=servers)
    except (OSError,ValueError,AttributeError,TypeError):
        raise Issue('无法解析本机 Codex 配置，未发出模型请求。请检查配置文件。') from None

def check_login(target,cli):
    if target['custom']:return
    try:
        status=subprocess.run([cli,'login','status'],capture_output=True,timeout=12,creationflags=subprocess.CREATE_NO_WINDOW)
    except (OSError,subprocess.TimeoutExpired):raise Issue('无法检查本机 Codex CLI 登录状态，未发送请求。')
    if status.returncode and b'not logged in' in (status.stdout+status.stderr).lower():
        raise Issue('默认 Codex CLI 尚未登录。请在本机 PowerShell 运行 codex login，成功后重新预览。未发送请求。')

def codex_error(err,custom):
    err=err.lower()
    if any(i in err for i in [b'429',b'insufficient_quota',b'rate limit',b'quota exceeded']):return '模型服务额度不足或请求过于频繁，请核对服务额度。'
    if any(i in err for i in [b'401',b'unauthorized',b'invalid_api_key',b'authentication failed',b'not logged in',b'please run codex login']):
        return '本机配置的模型服务认证失败，请在原服务中检查授权并重新预览。' if custom else '默认 Codex CLI 授权失效。请在 PowerShell 运行 codex login 后重新预览。'
    if b'403' in err or b'forbidden' in err:return '模型服务拒绝访问，请检查模型和服务权限。'
    if b'web_search' in err and any(x in err for x in (b'unsupported',b'not supported',b'unknown tool')):return '当前模型服务不支持在线检索。请取消勾选公开检索并自行提供资料。'
    if any(i in err for i in [b'model_not_found',b'model is not supported',b'model not found',b'unknown model']):return '所选模型暂不可用，请检查本机 Codex 的服务和模型配置。'
    if any(i in err for i in [b'failed to connect',b'error sending request',b'timed out',b'tls error',b'certificate',b'connection reset',b'dns error',b'stream disconnected']):return '无法稳定连接模型服务。请检查网络及服务状态，未自动重新提交任务。'
    if any(i in err for i in [b'unknown feature',b'unexpected argument',b'error loading config',b'invalid configuration',b'invalid value']):return '本机 Codex CLI 与启动参数或配置不兼容，请检查版本和配置。'
    return 'Codex 没有生成可用正文。未能确认具体原因，请检查服务状态和额度。'

def run_codex(task,web):
    cli=checked_cli()
    target=codex_target()
    with tempfile.TemporaryDirectory(prefix='berkshire-') as temp:
        dest=Path(temp)/'answer.txt'
        args=[cli,'exec','--ephemeral','--skip-git-repo-check','--sandbox','read-only',
              '--disable','plugins','--disable','apps','--disable','hooks',
              '--disable','shell_tool','--disable','multi_agent','--disable','multi_agent_v2',
              '-c','web_search="'+('live' if web else 'disabled')+'"',
              '-c','model_reasoning_effort="medium"',
              '--color','never','--output-last-message',str(dest)]
        for server in target['servers']:
            args.extend(['-c',f'mcp_servers.{server}.enabled=false'])
        args.append('-')
        try:
            proc=subprocess.run(args,cwd=temp,input=task.encode('utf8'),stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,
                                timeout=900,creationflags=subprocess.CREATE_NO_WINDOW)
        except subprocess.TimeoutExpired:raise Issue('Codex 任务超过 15 分钟，已停止等待，可能消耗额度。')
        except OSError as exc:raise launch_issue(exc) from None
        if proc.returncode or not dest.is_file():
            raise Issue(codex_error(proc.stderr,target['custom']))
        answer=dest.read_text(encoding='utf-8-sig').strip()
        if not answer:raise Issue('模型未返回正文。')
        return {'draft':answer}

class Library:
    def __init__(self,db,load,ds,paid):
        self.db=db;self.load=load;self.ds=ds;self.paid=paid
        self.pending={};self.lock=threading.Lock();self.jobs={}
    def restore(self):
        for job in deep.recover(self.db):
            self.jobs[job['id']]=job
    def issue_ticket(self,p):
        ticket=secrets.token_urlsafe(24)
        with self.lock:
            for key in list(self.pending):
                if self.pending[key][0]<time.time():self.pending.pop(key)
            if len(self.pending)>=12:self.pending.pop(next(iter(self.pending)))
            self.pending[ticket]=(time.time()+300,p)
        return ticket
    def get(self,path,q):
        if path=='/api/skills':
            profile=deep.key_profile()
            return dict(items=list(CAT.values()),codex=bool(find_codex()),deep=list(deep.ROLES),
                        researchReady=bool(profile),keyProfile=profile)
        if path=='/api/skills/source':return {'text':source(q.get('id'))}
        if path=='/api/skills/jobs':
            with self.lock:return [dict(j) for j in reversed(list(self.jobs.values()))][:12]
        raise Issue('未知操作。')
    def save(self,p,result=None):
        now=datetime.now().strftime('%Y-%m-%d %H:%M:%S');engine=p['engine'];key=secrets.token_hex(12)
        report=dict(id=key,created=now,name=p['name'],code=p['code'],mode=p['title'],engine=ROLES[engine],skill=p['skill'],
                    parts=list(p['parts']),attach=p['attach'],values=p['values'],web=p.get('web',False))
        if result:
            report['parts'].insert(0,[ROLES[engine]+(' · 脱敏摘要解读' if engine=='deepseek' else ' · 原版技能研究')+'（待核实）',result['draft']])
            if engine=='deepseek':report['usage']={i:result[i] for i in ('model','prompt_tokens','completion_tokens','total_tokens')}
        else:report['parts'].insert(0,['工作底稿说明','仅整理本地输入、可用数据和执行清单。未调用模型，未执行联网深研或完整评测。'])
        self.db('insert into reports values(?,?,?,?,?,?,?)',(key,now,p['code'],p['name'],p['title'],report['engine'],json.dumps(report,ensure_ascii=False)))
        return report
    def worker(self,key,p):
        try:
            if p['engine']=='deep':
                def notify(changes):
                    with self.lock:self.jobs[key].update(changes)
                report=deep.Pipeline(p,self.db,notify).run()
            else:
                data=self.ds(p['task'],True,1800) if p['engine']=='deepseek' else run_codex(p['task'],p['web'])
                report=self.save(p,data)
            final=dict(status='done',report=report['id'],quality=report.get('quality',''))
        except Issue as e:final=dict(status='failed',error=str(e))
        except Exception: final=dict(status='failed',error='处理或保存失败。未自动再次提交，请先核对额度。')
        try:
            with self.lock:self.jobs[key].update(final)
        finally:self.paid.release()
    def post(self,path,b):
        if path=='/api/skills/resolve': return resolve(b.get('text',''))
        if path=='/api/skills/public-data':
            k=b.get('skill'); values=b.get('values')
            if not isinstance(k,str) or k not in CAT or not isinstance(values,dict): raise Issue('请选择公司研究技能。')
            if not any(f['kind'] in ('stock','stocks') for f in CAT[k]['fields']): raise Issue('本技能不附加公开数据。')
            snaps=matched_snapshots(k,values,self.load)
            return {'parts':public_parts(snaps)}
        if path=='/api/skills/brief':return brief_from_ratios(b,self.load)
        if path=='/api/skills/resume' or (path=='/api/skills/prepare' and b.get('engine')=='deep'):
            if path.endswith('/resume'):
                with self.lock:
                    if self.jobs.get(b.get('run'),{}).get('status')=='running':raise Issue('请等待当前任务完成。')
                p=deep.resume(self.db,b)
            else:p=deep.build(b,self.load)
            result=deep.preview(p)
            result['ticket']=self.issue_ticket(p)
            return result
        if path=='/api/skills/prepare':
            p=prepare(b,self.load)
            if p['engine']=='local':return {'report':self.save(p)}
            route=None
            if p['engine']=='codex':
                target=codex_target();check_login(target,checked_cli())
                route={k:target[k] for k in ('label','model','custom')};p['route']=route
            preview=self.ds(p['task'],False,1800) if p['engine']=='deepseek' else {'messages':[{'role':'user','content':p['task']}]}
            ticket=self.issue_ticket(p)
            return dict(preview=preview,route=route,ticket=ticket,engine=p['engine'],web=p.get('web',False),name=p['name'],title=p['title'])
        if path=='/api/skills/discard':
            with self.lock:self.pending.pop(b.get('ticket'),None)
            return {'ok':True}
        if path!='/api/skills/run':raise Issue('未知操作。')
        if not self.paid.acquire(False):raise Issue('已有模型任务进行中，暂时无法提交新任务。')
        try:
            with self.lock:
                item=self.pending.pop(b.get('ticket'),None)
                if not item or item[0]<time.time():raise Issue('预览已使用或已过期，请重新预览。')
                p=item[1];key=secrets.token_hex(12)
                if p['engine']=='deep':
                    key=deep.confirm(self.db,p,b.get('ack'))
                    self.jobs.pop(key,None)
                if p['engine']=='codex':
                    target=codex_target()
                    if any(target[k]!=v for k,v in p['route'].items()):raise Issue('模型或服务已更改，请重新预览。')
                self.jobs[key]=dict(id=key,name=p['name'],title=p['title'],engine=ROLES[p['engine']],status='running',start=int(time.time()))
                if p['engine']=='deep':self.jobs[key].update(deep.progress(p))
                if len(self.jobs)>24:self.jobs.pop(next(iter(self.jobs)))
            threading.Thread(target=self.worker,args=(key,p),daemon=True).start()
            return {'job':key}
        except Exception:
            self.paid.release();raise
