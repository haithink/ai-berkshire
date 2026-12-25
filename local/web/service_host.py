"""Per-user Windows supervisor for the AI Berkshire loopback web workspace."""
import argparse
from datetime import datetime
import http.client
import json
import logging
from logging.handlers import RotatingFileHandler
import msvcrt
import os
from pathlib import Path
import subprocess
import sys
import time
import webbrowser

WEB = Path(__file__).resolve().parent
RUNTIME = Path(os.environ['LOCALAPPDATA']) / 'AI-Berkshire' / 'runtime'
OFF = RUNTIME / 'stopped'
RESTART = RUNTIME / 'restart'
LOG = RUNTIME / 'service.log'
HEARTBEAT = RUNTIME / 'supervisor.json'
TASK = 'AI-Berkshire-Local'
APP = 'berkshire-local-v1'
SITE = 'http://127.0.0.1:18761/'
LOGGING = logging.getLogger('AI-Berkshire')


def health():
    # Never use system proxies or redirects for local health checks.
    conn = http.client.HTTPConnection('127.0.0.1',18761,timeout=3)
    try:
        conn.request('GET','/health')
        res = conn.getresponse()
        data = json.loads(res.read(2048))
        if res.status == 200 and isinstance(data,dict) and data.get('app') == APP:
            return data
        return {'other':True}
    except ConnectionRefusedError:
        return None
    except (ValueError,OSError,http.client.HTTPException):
        return {'unknown':True}
    finally:
        conn.close()


def heartbeat():
    try:
        status = json.loads(HEARTBEAT.read_text('utf-8'))
        return 0 <= time.time()-status['time'] < 45
    except (OSError,ValueError,KeyError,TypeError):
        return False


def stop_request():
    if OFF.exists():return 'stop'
    if RESTART.exists():return 'restart'
    return ''


def retry_delay(failures):
    return min(300,5*2**min(6,max(0,failures-1)))


def watch():
    if OFF.exists():return
    # Windows releases this lock even on unexpected exit. The server also binds exclusively.
    with (RUNTIME/'supervisor.lock').open('a+b') as guard:
        guard.seek(0)
        try:msvcrt.locking(guard.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:return
        handler=RotatingFileHandler(LOG,maxBytes=1024*1024,backupCount=4,encoding='utf-8')
        handler.setFormatter(logging.Formatter('%(asctime)s %(message)s',datefmt='%Y-%m-%d %H:%M:%S'))
        LOGGING.setLevel(logging.INFO)
        LOGGING.addHandler(handler)
        LOGGING.info('监护启动 pid=%s',os.getpid())
        try:monitor()
        except Exception as e:
            LOGGING.error('监护异常 %s',type(e).__name__)
            raise
        finally:
            HEARTBEAT.unlink(missing_ok=True)
            LOGGING.info('监护结束')
            LOGGING.removeHandler(handler)
            handler.close()


def monitor():
    child=None
    failures=0
    previous=None
    last=time.time()
    launch_at=0
    started=0
    while True:
        now=time.time()
        if now-last>45:
            LOGGING.info('检测到 %.0f 秒调度间隔，已重新检查服务（可能为睡眠或时钟变化）',now-last)
        last=now
        tmp=HEARTBEAT.with_suffix('.tmp')
        try:
            tmp.write_text(json.dumps(dict(time=now,pid=os.getpid())),'utf-8')
            os.replace(tmp,HEARTBEAT)
        except OSError:pass
        if child is not None and child.poll() is not None:
            rc=child.returncode
            child=None
            if OFF.exists():
                LOGGING.info('服务按要求停止，退出码 %s',rc)
                return
            if rc==0 and RESTART.exists():
                LOGGING.info('已保存断点，按要求重启')
                failures=0
                launch_at=0
            else:
                failures=1 if now-started>=120 else failures+1
                delay=retry_delay(failures)
                LOGGING.warning('服务退出，退出码 %s，%s 秒后重试',rc,delay)
                launch_at=now+delay
        state=health()
        if state and state.get('app')==APP:
            label=('托管' if state.get('managed') else '独立实例',state.get('pid'),state.get('active'),state.get('pendingStop'),state.get('diskWait'))
        elif state:
            label=('端口被占用或健康检查超时，未终止其他进程',)
        else:label=('等待本机服务',)
        if label!=previous:
            LOGGING.info('状态 %s',label)
            previous=label
        if OFF.exists():
            if child is None and not (state and state.get('managed')):return
        elif state is None and child is None and now>=launch_at:
            RESTART.unlink(missing_ok=True)
            python=Path(sys.executable).with_name('python.exe')
            try:
                child=subprocess.Popen([str(python),'-I','-B','-X','utf8','-S',str(WEB/'server.py'),'--managed'],
                    cwd=WEB,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW)
                started=now
                LOGGING.info('启动本机服务 pid=%s',child.pid)
            except OSError as e:
                failures+=1
                launch_at=now+retry_delay(failures)
                LOGGING.error('启动失败 %s，稍后重试',type(e).__name__)
        time.sleep(3 if child is None or not state or stop_request() else 8)


def command(action):
    RUNTIME.mkdir(parents=True,exist_ok=True)
    if action=='watch':
        watch()
        return 0
    if action=='stop':
        OFF.touch()
        RESTART.unlink(missing_ok=True)
        print('已停用自动启动。当前下载会保存断点，研究或备份完成后服务退出。')
        return 0
    if action=='status':
        print('自动启动已停用' if OFF.exists() else '监护在线' if heartbeat() else '监护未响应')
        info=health() or {}
        print('服务在线' if info.get('app')==APP else '服务未就绪')
        print('日志',LOG)
        return 0
    OFF.unlink(missing_ok=True)
    if action=='restart':
        RESTART.touch()
    if not heartbeat():
        # Ask the registered task to start in the user's own logon session.
        exe=Path(os.environ['SystemRoot'])/'System32'/'schtasks.exe'
        try:
            rc=subprocess.run([str(exe),'/Run','/TN',TASK],capture_output=True,
                timeout=10,creationflags=subprocess.CREATE_NO_WINDOW).returncode
        except (OSError,subprocess.TimeoutExpired):rc=1
        if rc:
            subprocess.Popen([str(Path(sys.executable).with_name('pythonw.exe')),'-I','-B','-X','utf8','-S',
                str(WEB/'service_host.py'),'watch'],cwd=WEB,stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
    for _ in range(25):
        if (health() or {}).get('app')==APP and not RESTART.exists():
            if action=='open':webbrowser.open(SITE)
            print('AI Berkshire 在线',SITE)
            return 0
        time.sleep(1)
    print('服务尚未就绪，请查看',LOG)
    return 1


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['watch','open','start','restart','stop','status'])
    sys.exit(command(parser.parse_args().action))
