"""Content-addressed Restic snapshots for the managed data archive."""
from pathlib import Path
from datetime import datetime
import hashlib,json,os,sqlite3,subprocess,threading,time
from contextlib import closing
from data_backup import safe
import backup_secret

INTERVAL=6*3600
TAG='ai-berkshire-lixinger'
HOST='AI-Berkshire-local'
class BackupManager:
    def __init__(self,center):
        self.center=center
        self.lock=threading.RLock()
        self.thread=None;self.proc=None;self.running=False;self.stop=threading.Event()
        self.retry_at=0.;self.last_tick=0.;self.change_serial=0;self.backed_serial=0
        self.folder=Path(center.target)/'restic-repository'
        self.state_path=Path(center.root)/'Backup/repository-state.json'
        self.stage=Path(center.root)/'Backup/ResticMeta'
        self.state=dict(enabled=True,engine='restic',phase='waiting',message='等待初始化增量备份仓库。',
          last_success=0,last_folder='',completed=0,total=0,bytes=0,copied=0,reused=0,needs_retry=True,
          addedBytes=0,storedBytes=0,last_snapshot='',checked='',verified='',legacyPreserved=True)
        try:
            if self.state_path.stat().st_size<65536:
                old=json.loads(self.state_path.read_text('utf8'))
                if isinstance(old,dict):self.state.update(old)
        except (OSError,ValueError,TypeError):pass
        if self.state['phase'] in ['preparing','copying','verifying']:
            self.state.update(phase='interrupted',needs_retry=True,message='上次仓库备份中断，将复用已写入的数据块。')
    def _save(self):
        self.center.check()
        self.state_path.parent.mkdir(exist_ok=True)
        temp=self.state_path.with_suffix('.pending')
        temp.write_text(json.dumps(self.state,ensure_ascii=False,allow_nan=False),'utf8')
        temp.replace(self.state_path)
    def status(self):
        with self.lock:
            return dict(self.state,running=self.running,intervalHours=6,
                        nextCheck=max(0,int(self.retry_at-time.time())),folder=str(self.folder))
    def tick(self):
        t=time.time()
        with self.lock:
            if self.running or t-self.last_tick<30:return
            self.last_tick=t
            if not self.state['enabled'] or t<self.retry_at:return
        try:
            self.center.check()
            if not self.center.paired():
                with self.lock:self.state.update(phase='offline',message='F盘未连接，接入后自动继续增量备份。')
                return
            due=t-self.state.get('last_success',0)>=INTERVAL
            idle=self.center.active is None and self.change_serial>self.backed_serial and t-self.state.get('last_success',0)>=900
            if self.center.active is not None:
                with self.lock:self.state.update(message='等待当前下载完成后建立一致性仓库快照。')
                return
            if due or idle or self.state.get('needs_retry'):self.start()
        except (OSError,ValueError,RuntimeError):self.retry_at=t+120
    def before_write(self,path):
        with self.lock:self.change_serial+=1
    def start(self,manual=False):
        self.center.check()
        if not self.center.paired():raise ValueError('请接入已绑定的F盘。')
        if self.center.active is not None:raise ValueError('请等待当前下载完成，再创建仓库快照。')
        if not backup_secret.TOOL.is_file() or not backup_secret.PASSWORD.is_file():
            raise ValueError('备份工具或本机仓库凭据未就绪。')
        with self.lock:
            if self.running:
                if manual:raise ValueError('仓库备份正在运行。')
                return {'ok':True}
            self.running=True;self.stop.clear()
            self.state.update(phase='preparing',message='准备增量仓库快照…',completed=0,total=0,bytes=0,copied=0,reused=0,
                              addedBytes=0,storedBytes=0,started=datetime.now().astimezone().isoformat(timespec='seconds'))
            self._save()
            self.thread=threading.Thread(target=self._run,daemon=True,name='restic-backup')
            self.thread.start()
        return {'ok':True}
    def shutdown(self,timeout=8):
        self.stop.set()
        proc=self.proc
        if proc and proc.poll() is None:proc.terminate()
        t=self.thread
        if t and t is not threading.current_thread():t.join(timeout)
    def _command(self,args,progress=None,timeout=None):
        if self.stop.is_set():raise InterruptedError('仓库备份已中断，已写入数据块保留。')
        cmd=[str(backup_secret.TOOL),'-r',str(self.folder),'--no-cache' if args[0]=='check' else '--cache-dir',*([] if args[0]=='check' else [str(backup_secret.HOME/'cache')]),*args]
        env=backup_secret.env()
        env.update(GOMAXPROCS='4')
        proc=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,
          env=env,cwd=self.center.root,text=True,encoding='utf8',errors='replace',creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        env.pop('RESTIC_PASSWORD',None);self.proc=proc
        lines=[];start=time.monotonic()
        try:
            for line in proc.stdout:
                if len(line)>200000:raise ValueError('备份工具响应异常')
                line=line.strip()
                if not line:continue
                lines.append(line)
                if len(lines)>2000:lines=lines[-2000:]
                if progress:progress(line)
                if self.stop.is_set():proc.terminate()
                if timeout and time.monotonic()-start>timeout:
                    proc.terminate();raise OSError('备份工具超时')
            rc=proc.wait(timeout=10)
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:proc.wait(timeout=8)
                except subprocess.TimeoutExpired:proc.kill();proc.wait()
            if proc.stdout:proc.stdout.close()
            self.proc=None
        if self.stop.is_set():raise InterruptedError('仓库备份已中断，自动续传会复用已写入数据块。')
        if rc:
            # RESTIC_PASSWORD is never present in command text, stdout or progress.
            tail=' '.join(lines[-3:])[:650]
            raise OSError('Restic退出码 '+str(rc)+' · '+tail)
        return '\n'.join(lines)
    def _progress(self,line):
        try:x=json.loads(line)
        except ValueError:return
        kind=x.get('message_type')
        with self.lock:
            if kind=='status':
                self.state.update(total=x.get('total_files',0),completed=x.get('files_done',0),bytes=x.get('bytes_done',0),
                  elapsed=x.get('seconds_elapsed',0),remaining=x.get('seconds_remaining'),percent=x.get('percent_done'),
                  message='正在扫描和增量写入，未变化内容直接复用。')
            elif kind=='summary':
                self.summary=x
                self.state.update(total=x.get('total_files_processed',0),completed=x.get('total_files_processed',0),
                  bytes=x.get('total_bytes_processed',0),copied=x.get('files_new',0)+x.get('files_changed',0),
                  reused=x.get('files_unmodified',0),addedBytes=x.get('data_added',0),storedBytes=x.get('data_added_packed',0),
                  duration=x.get('total_duration',0))
            if time.monotonic()-getattr(self,'saved',0)>3:
                self.saved=time.monotonic();self._save()
    def _meta(self):
        self.stage.mkdir(parents=True,exist_ok=True)
        dest=self.stage/'index.sqlite3'
        temp=self.stage/'index.next'
        with self.center.db() as source,closing(sqlite3.connect(temp)) as target:
            source.backup(target)
            if target.execute('pragma quick_check').fetchone()[0]!='ok':raise ValueError('源数据库快照校验失败。')
            files,count=target.execute('select count(*),coalesce(sum(bytes),0) from inventory where n>0').fetchone()
            pdf,pdfbytes=target.execute('select count(*),coalesce(sum(bytes),0) from pdf_queue where bytes>0').fetchone()
        temp.replace(dest)
        manifest=dict(format=1,created=self.state['started'],original=str(self.center.dir),database='index.sqlite3',
          sourceFiles=files+pdf,sourceBytes=count+pdfbytes,
          restore=dict(data='D/InvestmentData/Lixinger',database='D/InvestmentData/Backup/ResticMeta/index.sqlite3'),
          scope=['Parquet','Filings','index.sqlite3'],credentialsIncluded=False)
        (self.stage/'restore-layout.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),'utf8')
        with self.lock:
            self.snapshot_serial=self.change_serial
            self.state.update(total=files+pdf+2,sourceBytes=count+pdfbytes,sourceFiles=files+pdf)
            self._save()
        return [self.center.parquet,*([self.center.dir/'Filings'] if (self.center.dir/'Filings').is_dir() else []),self.stage]
    def _run(self):
        try:
            if not self.center.paired():raise OSError('F盘已断开')
            safe(self.folder)
            if not (self.folder/'config').is_file():
                if self.folder.exists() and any(self.folder.iterdir()):raise ValueError('目标仓库目录已含未知内容')
                self._command(['init','--repository-version','2'])
            else:self._command(['unlock'])
            self.summary=None
            # Existing downloads finish first. Freeze atomic source replacements while Restic reads.
            # Read-only analysis and API status remain available.
            while not self.center.disk.acquire(timeout=.4):
                if self.stop.is_set():raise InterruptedError('备份已中断')
            try:
                self.center.check()
                if not self.center.paired():raise OSError('F盘已断开')
                inputs=self._meta()
                with self.lock:self.state.update(phase='copying',message='按内容去重备份，主库写入暂时等待。');self._save()
                self._command(['backup','--json','--host',HOST,'--tag',TAG,'--pack-size','32','--compression','fastest',
                               '--exclude','*.pending','--exclude','*.copying',*[str(p) for p in inputs]],self._progress)
            finally:self.center.disk.release()
            if not self.summary or not self.summary.get('snapshot_id'):raise ValueError('未取得完整快照ID')
            sid=self.summary['snapshot_id']
            with self.lock:
                full=not self.state.get('verified') or time.time()-self.state.get('fullCheckAt',0)>30*86400
                self.state.update(phase='verifying',message='正在通读校验首份仓库数据…' if full else '正在校验仓库索引和快照完整性…')
                self._save()
            self._command(['check',*(['--read-data'] if full else [])])
            size=self.state['bytes']
            when=datetime.now().astimezone().isoformat(timespec='seconds')
            with self.center.db() as c:c.execute('insert into backups values(?,?,?)',(when,'restic:'+sid,size))
            with self.lock:
                self.state.update(phase='done',message='仓库增量备份完成，快照及校验已通过。',last_snapshot=sid,last_folder='restic:'+sid,
                    last_success=time.time(),checked=when,needs_retry=False,percent=1.)
                if full:self.state.update(verified=when,fullCheckAt=time.time())
                self.backed_serial=self.snapshot_serial
                self._save()
            (Path(self.center.target)/'restic-latest.json').write_text(json.dumps(dict(snapshot=sid,completed=when,bytes=size),ensure_ascii=False),'utf8')
        except Exception as exc:
            with self.lock:
                self.state.update(phase='interrupted' if isinstance(exc,InterruptedError) else 'error',needs_retry=True,message=str(exc)[:800])
                self.retry_at=time.time()+120
                try:self._save()
                except Exception:pass
        finally:
            with self.lock:self.running=False
