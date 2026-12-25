"""Local provider preferences. A separate desktop process owns secret input and HTTP."""
import time, base64, hashlib, json, os, re, secrets, subprocess, threading
from datetime import datetime, timezone, timedelta
from decimal import Decimal, ROUND_CEILING
from pathlib import Path
from urllib.parse import urlsplit
from research import Issue

FILE=Path(os.environ['LOCALAPPDATA'])/'AI-Berkshire'/'research-provider.json'
BRIDGE=Path(__file__).with_name('partner_bridge.ps1')
BJT=timezone(timedelta(hours=8))
LOCK=threading.Lock()
STAGED={}
def endpoint(cfg):
    return cfg['base']+('/chat/completions' if cfg['protocol']=='openai' else '/v1/messages')
RATES=('offIn','offOut','peakIn','peakOut')
DEFAULT={'offIn':'1','offOut':'4','peakIn':'2','peakOut':'8'}
INITIAL={'active':'official','revision':'initial','custom':None}
TEST_FILE=FILE.with_name('model-connection-test.json')
TEST_LIMIT=64
class BeforeSend(Issue): pass

def period(at=None):
    now=(at or datetime.now(BJT)).astimezone(BJT)
    return 'peak' if now.weekday()<5 and (9<=now.hour<12 or 14<=now.hour<18) else 'off'

def cost(cfg,i,o,band=None):
    rates=cfg['rates'] if cfg else DEFAULT
    def amount(b):return Decimal(rates[b+'In'])*i+Decimal(rates[b+'Out'])*o
    total=amount(band) if band else max(amount('peak'),amount('off'))
    return int(total.to_integral_value(rounding=ROUND_CEILING))

def parse(d):
    if not isinstance(d,dict):raise Issue('请检查平台设置。')
    base=str(d.get('base','')).strip().rstrip('/')
    protocol=d.get('protocol','openai')
    if protocol not in ('openai','anthropic','anthropic-key'):raise Issue('请选择协议。')
    if protocol=='openai':base=base.removesuffix('/chat/completions')
    else:base=base.removesuffix('/v1/messages').removesuffix('/v1')
    if len(base)>210 or not re.fullmatch(r'https://[a-zA-Z0-9.-]+(?::[0-9]{1,5})?(?:/[a-zA-Z0-9._~-]+)*',base):
        raise Issue('请填写 HTTPS API 地址，不含参数、密钥或账号。')
    try:u=urlsplit(base);port=u.port
    except ValueError:raise Issue('API 端口无效。') from None
    if (not re.fullmatch(r'(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}',u.hostname)
        or u.hostname.endswith(('.local','.localhost','.internal')) or u.hostname=='api.deepseek.com'
        or port==0 or any(x in ('.','..') for x in u.path.split('/')) or re.search(r'sk-[A-Za-z0-9_-]{10,}',base,re.I)):
        raise Issue('请使用第三方平台的公开 HTTPS 域名及 API 路径。')
    model=str(d.get('model','')).strip()
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:/-]{0,119}',model) or re.search('sk-',model,re.I):
        raise Issue('请填写平台提供的模型 ID，不要在此输入密钥。')
    rates={}
    if not isinstance(d.get('rates'),dict):raise Issue('请填写人民币费率。')
    for k in RATES:
        x=str(d['rates'].get(k,'')).strip()
        if not re.fullmatch(r'\d{1,5}(?:\.\d{1,6})?',x) or Decimal(x)<=0:
            raise Issue('请填写四项正数费率，每百万 tokens 人民币价格，最多六位小数。')
        rates[k]=x
    return dict(base=base,model=model,protocol=protocol,rates=rates,tools=d.get('tools') is True)

def read():
    try:
        raw=json.loads(FILE.read_text(encoding='utf8'))
        if raw['active'] not in ('official','custom') or not re.fullmatch('[a-f0-9]{24}',raw['revision']):raise ValueError()
        if raw['custom']!=parse(raw['custom']) or not isinstance(raw['sealed'],str) or not raw['sealed']:raise ValueError()
        return raw
    except FileNotFoundError:return INITIAL.copy()
    except Exception:raise Issue('平台配置不可读取，已停止调用。请检查本机配置文件。') from None

def status(official):
    r=read()
    return dict(active=r['active'],revision=r['revision'],custom=r['custom'],official=official,
                band=period(),time=datetime.now(BJT).strftime('%H:%M'),default=DEFAULT,
                connectionTest=last_test(r,official))

def test_identity(raw,official):
    identity=dict(revision=raw['revision'],active=raw['active'])
    if raw['active']=='official':
        path=Path(os.environ['LOCALAPPDATA'])/('QuantDeepSeek/api-key.dpapi' if official=='assistant'
             else 'AI-Berkshire/deepseek-research.dpapi')
        try:identity['keyStamp']=(official,path.stat().st_mtime_ns,path.stat().st_size)
        except OSError:identity['keyStamp']=None
    return hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest()

def last_test(raw,official):
    try:
        saved=json.loads(TEST_FILE.read_text(encoding='utf8'))
        return saved['result'] if saved['identity']==test_identity(raw,official) else None
    except (OSError,ValueError,KeyError,TypeError):return None

def save_test(raw,official,result):
    TEST_FILE.parent.mkdir(exist_ok=True,parents=True)
    temp=TEST_FILE.with_suffix('.'+secrets.token_hex(6)+'.tmp')
    try:
        temp.write_text(json.dumps(dict(identity=test_identity(raw,official),result=result),ensure_ascii=False),encoding='utf8')
        temp.replace(TEST_FILE)
    finally:temp.unlink(missing_ok=True)

def test_connection(b,official):
    """One short model request against the saved configuration, without research or tools."""
    with LOCK:
        raw=read()
        if b.get('revision')!=raw['revision']:raise BeforeSend('配置已变化，请刷新后测试。')
        if raw['active']=='official' and not official:raise BeforeSend('请先配置模型密钥。')
        cfg=raw['custom'] if raw['active']=='custom' else None
        body=dict(model=cfg['model'] if cfg else 'deepseek-flash',max_tokens=TEST_LIMIT,stream=False,
                  messages=[dict(role='user',content='Reply exactly OK.')])
        result=dict(state='running',ok=False,testedAt=datetime.now(BJT).isoformat(timespec='seconds'),
                    model=body['model'],route=endpoint(cfg) if cfg else 'https://api.deepseek.com/chat/completions',
                    protocol=cfg['protocol'] if cfg else 'openai',band=period(),outputLimit=TEST_LIMIT,
                    seconds=0,message='正在发送一次短请求…',cost=None)
        save_test(raw,official,result)
        started=time.monotonic()
        try:
            if cfg:
                # No search or Fetch requests are issued by a connection test.
                response=normalize(cfg,bridge('test',raw,payload(cfg,body)))
            else:
                from deep_research import invoke as send
                body['thinking']={'type':'disabled'}
                response=send('test',body,official)
            choice=response['choices'][0]
            finish=choice.get('finish_reason')
            text=choice.get('message',{}).get('content')
            u=response.get('usage') or {}
            i,o=u.get('prompt_tokens'),u.get('completion_tokens')
            valid_usage=type(i)==int and i>0 and type(o)==int and o>=0
            result.update(inputTokens=i if valid_usage else None,outputTokens=o if valid_usage else None,
                          cost=format(Decimal(cost(cfg,i,o,result['band']))/1000000,'.6f') if valid_usage else None)
            if not isinstance(text,str) or not text.strip():
                result.update(state='warning',message='接口已响应，但没有返回文本。请检查模型及平台推理设置。')
            elif finish!='stop':
                result.update(state='warning',message='接口已响应，输出达到测试上限或未正常结束，尚不能确认完整调用通过。')
            elif not valid_usage:
                result.update(state='warning',message='模型已返回文本，但平台未提供有效 Token 用量。现有深研需要该字段计费。')
            else:
                result.update(state='success',ok=True,message='测试通过，已验证当前密钥、地址、模型和协议可完成一次短文本请求。')
        except (Issue,KeyError,IndexError,TypeError,ValueError) as exc:
            message=str(exc) if isinstance(exc,Issue) else '接口响应格式不兼容，请检查协议及模型。'
            result.update(state='error',message=message+' 此次请求未自动重试。')
        result['seconds']=round(time.monotonic()-started,2)
        save_test(raw,official,result)
        return dict(connectionTest=result)

def bridge(op,raw,body=None):
    # Password and encrypted blob never appear in command-line arguments or in web responses.
    ps=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    cfg=raw.get('custom')
    data={} if op=='import' else dict(endpoint=endpoint(cfg),model=cfg['model'],protocol=cfg['protocol'],
              sealed=raw.get('sealed',''),body=json.dumps(body,ensure_ascii=False,allow_nan=False))
    try:
        result=subprocess.run([str(ps),'-NoProfile','-NonInteractive','-STA','-File',str(BRIDGE),'-Operation',op],
            input=base64.b64encode(json.dumps(data,ensure_ascii=False,allow_nan=False).encode())+b'\n',
            capture_output=True,timeout=45 if op=='test' else 625 if op in ('chat','market') else 300 if op in ('setup','import') else 18,
            creationflags=subprocess.CREATE_NO_WINDOW)
    except (OSError,subprocess.TimeoutExpired):
        if op in ('chat','test','market'):raise Issue('第三方模型超时或连接失败，可能计费，未重试。') from None
        raise BeforeSend('密钥窗口未启动或已超时，未更改配置。') from None
    rc=result.returncode
    if rc==25:raise BeforeSend('进入高峰时段，已停止发送。')
    if rc==21:raise BeforeSend('已取消，原配置保持不变。')
    if rc==22:raise BeforeSend('密钥格式不正确，请仅输入密钥本身。')
    if rc==23:raise BeforeSend('无法解密绑定到该地址的密钥，请重新设置。')
    if rc:
        if op not in ('chat','test','market'):raise BeforeSend('本机密钥操作失败，未更改配置。')
        reason={400:'参数或模型协议不被平台接受',401:'密钥无效或已过期',402:'账户余额不足',
                403:'没有该模型或接口的访问权限',404:'接口路径或模型不存在',405:'接口协议或请求方法不匹配',
                429:'平台限流或额度不足',12:'网络连接失败或请求超时',24:'平台响应含敏感字段，已隐藏'}
        raise Issue('第三方平台请求失败（%d），%s。'%(rc,reason.get(rc,'平台服务异常')))
    if op=='check':return True
    try:
        if op=='setup':
            s=result.stdout.decode('ascii').strip()
            if len(base64.b64decode(s,validate=True))<32:raise ValueError()
            return s
        obj=json.loads(result.stdout.decode('utf-8-sig'))
        if isinstance(obj,dict):return obj
    except (ValueError,UnicodeError):pass
    raise Issue('平台响应格式异常，操作已停止。')

def change(b,official):
    with LOCK:
        old=read()
        if b.get('revision')!=old['revision']:raise Issue('设置已变化，请刷新后再操作。')
        op=b.get('action')
        raw=old.copy()
        if op=='import':
            result=bridge('import',{})
            cfg=parse({**result,'rates':DEFAULT})
            if cfg['protocol']=='openai':raise Issue('导入协议无效。')
            ticket=secrets.token_hex(16)
            STAGED.clear()
            STAGED[ticket]=(time.monotonic()+600,old['revision'],cfg,result['sealed'])
            return dict(ticket=ticket,base=cfg['base'],model=cfg['model'],protocol=cfg['protocol'])
        if op=='official':
            if not official or not old['custom']:raise Issue('没有可切换的官方配置。')
            raw['active']='official'
        elif op in ('save','replace','custom','apply'):
            if op!='custom':
                cfg=parse(b.get('custom'))
                raw['custom']=cfg
                if op=='replace':raw['sealed']=bridge('setup',{'custom':cfg})
                elif op=='apply':
                    staged=STAGED.get(b.get('ticket',''))
                    if not staged or staged[0]<time.monotonic() or staged[1]!=old['revision']:
                        raise Issue('导入已过期，请重新粘贴。')
                    if any(cfg[k]!=staged[2][k] for k in ('base','protocol')):
                        raise Issue('导入后地址或协议发生变化，请重新导入。')
                    raw['sealed']=staged[3]
                elif not old['custom'] or any(cfg[k]!=old['custom'][k] for k in ('base','protocol')):
                    raise Issue('新地址必须单独输入密钥。')
            if not raw.get('sealed'):raise Issue('请先配置第三方密钥。')
            bridge('check',raw)
            raw['active']='custom'
        else:raise Issue('未知配置操作。')
        raw['revision']=secrets.token_hex(12)
        FILE.parent.mkdir(exist_ok=True,parents=True)
        tmp=FILE.with_suffix('.'+raw['revision']+'.tmp')
        try:
            tmp.write_text(json.dumps(raw,ensure_ascii=False),encoding='utf8')
            tmp.replace(FILE)
        finally:tmp.unlink(missing_ok=True)
        STAGED.clear()
        return status(official)

def invoke(plan,op,body,official,send):
    raw=read()
    if raw['revision']!=plan.get('providerRevision','initial'):
        raise BeforeSend('平台设置已变化，请重新预览。')
    if raw['active']=='custom':
        if plan.get('provider')!=raw['custom']:raise BeforeSend('第三方配置变化，请重新预览。')
        if op=='chat':
            if body['model']!=raw['custom']['model']:raise BeforeSend('模型 ID 已变化。')
            return normalize(raw['custom'],bridge('chat',raw,payload(raw['custom'],body)))
        if not raw['custom']['tools'] or not official or plan.get('toolProfile')!=official:
            raise BeforeSend('未启用官方搜索或其密钥来源已变化。')
        return send(op,body,official)
    return send(op,body,plan['keyProfile'])

def payload(cfg,body):
    # Third-party providers may not implement DeepSeek's thinking parameter.
    if cfg['protocol']=='openai':
        return {k:body[k] for k in ('model','max_tokens','stream','messages')}
    return dict(model=body['model'],max_tokens=body['max_tokens'],stream=False,
                system='\n'.join(m['content'] for m in body['messages'] if m['role']=='system'),
                messages=[m for m in body['messages'] if m['role']!='system'])

def normalize(cfg,result):
    if cfg['protocol']=='openai':return result
    try:
        u=result['usage']
        counts=[u['input_tokens'],u.get('cache_creation_input_tokens',0),u.get('cache_read_input_tokens',0)]
        if any(type(x)!=int or x<0 for x in counts):raise ValueError()
        content='\n'.join(v['text'] for v in result['content'] if v.get('type')=='text')
        reason={'end_turn':'stop','stop_sequence':'stop','max_tokens':'length'}.get(result['stop_reason'],'unknown')
        return dict(usage=dict(prompt_tokens=sum(counts),completion_tokens=u['output_tokens']),
                    choices=[dict(finish_reason=reason,message=dict(content=content))])
    except (KeyError,ValueError,AttributeError,TypeError):
        raise Issue('第三方 Messages 响应或用量缺失，已暂停并保留预估费用。') from None
