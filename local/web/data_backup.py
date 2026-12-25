"""Incremental verified snapshots of the managed archive, independent of its download queue."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import sqlite3
import threading
import time
import uuid

INTERVAL = 6*3600
COPY_SCHEMA = 'create table if not exists files(path text primary key,sha text,size integer,mtime integer,ctime integer)'


def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def safe(base, relative=''):
    base=Path(os.path.abspath(base))
    rel=PurePosixPath(relative)
    if rel.is_absolute() or any(p in ('.','..') or ':' in p or '\\' in p for p in rel.parts):
        raise ValueError('备份路径无效。')
    path=base.joinpath(*rel.parts)
    for p in [*reversed(path.parents),path]:
        if p.is_symlink() or (hasattr(p,'is_junction') and p.is_junction()):
            raise ValueError('备份路径不能为重定向链接。')
    return path


class BackupManager:
    def __init__(self, center):
        self.center=center
        self.lock=threading.RLock()
        self.thread=None
        self.running=False
        self.stop=threading.Event()
        self.entries={}
        self.candidates={}
        self.conn=None
        self.dirty=[]
        self.last_flush=0
        self.last_tick=0
        self.retry_at=0
        self.change_serial=0
        self.backed_serial=0
        self.folder=None
        self.state_path=Path(center.root)/'Backup'/'sync-state.json'
        self.state={'enabled':True,'phase':'waiting','message':'等待自动备份检查。','last_success':0,
                    'last_folder':'','partial':'','completed':0,'total':0,'bytes':0,'copied':0,'reused':0,'needs_retry':False}
        try:
            p=safe(center.root,'Backup/sync-state.json')
            if p.stat().st_size<65536:
                old=json.loads(p.read_text('utf-8'))
                if isinstance(old,dict):self.state.update(old)
        except (OSError,ValueError,TypeError):pass
        if self.state.get('phase') in ('copying','preparing','verifying'):
            self.state.update(phase='interrupted',needs_retry=True,message='上次备份被中断，将自动复用已校验文件重建快照。')

    def _save(self):
        self.center.check()
        p=safe(self.center.root,'Backup/sync-state.json')
        p.parent.mkdir(exist_ok=True)
        temp=safe(self.center.root,'Backup/sync-state.json.pending')
        temp.write_text(json.dumps(self.state,ensure_ascii=False),'utf-8')
        os.replace(temp,p)

    def status(self):
        with self.lock:
            return dict(self.state,running=self.running,intervalHours=INTERVAL//3600,
                        nextCheck=max(0,int(self.retry_at-time.time())),folder=str(self.folder or ''))

    def tick(self):
        now=time.time()
        with self.lock:
            if self.running or now-self.last_tick<30:return
            self.last_tick=now
            if not self.state.get('enabled',True) or now<self.retry_at:return
        try:
            self.center.check()
            if not self.center.paired():
                with self.lock:self.state.update(phase='offline',message='已绑定的F盘未连接，接入后自动继续。')
                return
            due=now-float(self.state.get('last_success',0))>=INTERVAL
            idle=self.center.active is None and self.change_serial>self.backed_serial and now-float(self.state.get('last_success',0))>=900
            if due or idle or self.state.get('needs_retry',False):self.start()
        except Exception:
            self.retry_at=now+60

    def start(self, manual=False):
        self.center.check()
        if not self.center.paired():raise ValueError('请接入已绑定的F盘。')
        with self.lock:
            if self.running:
                if manual:raise ValueError('已有增量备份正在运行。')
                return {'ok':True}
            self.running=True
            self.stop.clear()
            self.state.update(phase='preparing',message='正在建立一致性备份点…',completed=0,total=0,
                              bytes=0,copied=0,reused=0,started=datetime.now().astimezone().isoformat(timespec='seconds'))
            self.thread=threading.Thread(target=self._run,daemon=True,name='archive-backup')
            self.thread.start()
        return {'ok':True}

    def shutdown(self, timeout=5):
        self.stop.set()
        t=self.thread
        if t and t is not threading.current_thread():t.join(timeout)

    def _load_candidates(self, names):
        result={}
        for name in names:
            if not isinstance(name,str) or not re.fullmatch(r'\d{4}-\d\d-\d\dT\d{6}-[a-f0-9]{6}(?:\.partial)?',name):continue
            folder=safe(self.center.target,name)
            p=safe(folder,'copy-manifest.sqlite3')
            if not p.is_file():continue
            con=sqlite3.connect(p.as_uri()+'?mode=ro',uri=True)
            try:
                for path,sha,size,mtime,ctime in con.execute('select path,sha,size,mtime,ctime from files'):
                    if path=='index.sqlite3':continue
                    if re.fullmatch('[a-f0-9]{64}',sha):
                        result[path]=(folder,sha,size,mtime,ctime)
            finally:con.close()
        self.candidates=result

    def _begin(self):
        c=self.center
        if not c.paired():raise OSError('F盘已断开。')
        safe(c.target)
        with self.lock:
            previous=self.state.get('last_folder','')
            partial=self.state.get('partial','')
        self._load_candidates([previous,partial])
        name=datetime.now().astimezone().strftime('%Y-%m-%dT%H%M%S')+'-'+uuid.uuid4().hex[:6]
        folder=safe(c.target,name+'.partial')
        folder.mkdir()
        entries={}
        with c.disk:
            c.check()
            with c.db() as db:
                rows=db.execute('select kind,code,bytes from inventory where n>0').fetchall()
                total=0
                for row in rows:
                    kind,code,size=row['kind'],row['code'],row['bytes']
                    if not re.fullmatch(r'[a-z0-9-]+',kind) or not re.fullmatch(r'[A-Z0-9]{5,12}',code):
                        raise ValueError('下载索引中的文件身份无效。')
                    rel=('Parquet/index/'+kind[6:] if kind.startswith('index-') else 'Parquet/'+kind)+'/'+code+'.parquet'
                    entries[rel]={'state':'pending'}
                    total+=size or 0
                for code,filename,size in db.execute('select code,filename,bytes from pdf_queue where bytes>0'):
                    if not re.fullmatch(r'[0-9]{6}',code) or not isinstance(filename,str):
                        raise ValueError('PDF下载索引路径无效。')
                    rel=filename if filename.startswith('Filings/') else 'Filings/'+filename
                    if not rel.startswith('Filings/'+code+'/') or len(PurePosixPath(rel).parts)!=3:
                        raise ValueError('PDF下载索引路径无效。')
                    safe(c.dir,rel)
                    entries[rel]={'state':'pending'}
                    total+=size or 0
                if shutil.disk_usage(folder).free < total+c.meta.stat().st_size+256*1024*1024:
                    raise OSError('F盘空间不足，保留现有备份，等待处理。')
                dest=sqlite3.connect(folder/'index.sqlite3')
                try:
                    db.backup(dest)
                    if dest.execute('pragma quick_check').fetchone()[0]!='ok':raise ValueError('备份索引校验失败。')
                finally:dest.close()
            sig=digest(folder/'index.sqlite3')
            self.conn=sqlite3.connect(folder/'copy-manifest.sqlite3',check_same_thread=False)
            self.conn.execute(COPY_SCHEMA)
            self.conn.execute('insert into files values(?,?,?,?,?)',('index.sqlite3',sig,(folder/'index.sqlite3').stat().st_size,0,0))
            self.conn.commit()
            with self.lock:
                self.folder=folder
                self.entries=entries
                self.snapshot_serial=self.change_serial
                self.dirty=[]
                self.state.update(phase='copying',partial=folder.name,total=len(entries),
                                  bytes=(folder/'index.sqlite3').stat().st_size,
                                  message='正在增量备份，下载继续运行。',snapshot=name)
                self._save()
        return name,folder

    def _flush(self, force=False):
        # Caller holds self.lock, including calls from a source write hook.
        if self.conn and self.dirty and (force or len(self.dirty)>=500 or time.time()-self.last_flush>5):
            self.conn.executemany('insert or replace into files values(?,?,?,?,?)',self.dirty)
            self.conn.commit()
            self.dirty.clear()
            self.last_flush=time.time()
            self._save()

    def _capture(self, rel):
        c=self.center
        owner=False
        source=None
        with c.disk:
            with self.lock:
                entry=self.entries.get(rel)
                if not entry or entry['state']=='done':return
                if entry['state']=='copying':event=entry['event']
                elif not self.running or self.stop.is_set():return
                else:
                    if not c.paired():raise OSError('F盘已断开。')
                    source=safe(c.dir,rel).open('rb')
                    stat=os.fstat(source.fileno())
                    event=threading.Event()
                    entry.update(state='copying',event=event)
                    owner=True
        if not owner:
            event.wait()
            return
        dst=None
        try:
            dst=safe(self.folder,rel)
            dst.parent.mkdir(parents=True,exist_ok=True)
            candidate=self.candidates.get(rel)
            reused=False
            with source:
                if candidate and (stat.st_size,stat.st_mtime_ns,stat.st_ctime_ns)==candidate[2:]:
                    old=safe(candidate[0],rel)
                    if old.is_file() and old.stat().st_size==stat.st_size and digest(old)==candidate[1]:
                        # Reuse only a previously checksum-verified immutable file, never a live source.
                        os.link(old,dst)
                        sig=candidate[1]
                        reused=True
                if not reused:
                    temp=safe(self.folder,rel+'.copying')
                    hasher=hashlib.sha256()
                    with temp.open('xb') as output:
                        while True:
                            if self.stop.is_set():raise InterruptedError('备份已保留进度，将自动重新建立备份点。')
                            chunk=source.read(1024*1024)
                            if not chunk:break
                            output.write(chunk)
                            hasher.update(chunk)
                    sig=hasher.hexdigest()
                    if digest(temp)!=sig:raise ValueError('备份文件SHA256校验失败。')
                    os.replace(temp,dst)
            with self.lock:
                entry.update(state='done',sha=sig,size=stat.st_size,mtime=stat.st_mtime_ns,ctime=stat.st_ctime_ns)
                self.dirty.append((rel,sig,stat.st_size,stat.st_mtime_ns,stat.st_ctime_ns))
                self.state['completed']+=1
                self.state['bytes']+=stat.st_size
                self.state['reused' if reused else 'copied']+=1
                self._flush()
        finally:
            if source and not source.closed:source.close()
            event.set()

    def before_write(self, path):
        """Called under center.disk before atomic source replacement; errors never stop downloads."""
        try:
            with self.lock:self.change_serial+=1
            rel=Path(path).relative_to(self.center.dir).as_posix()
            self._capture(rel)
        except Exception as exc:
            self._failed(exc)

    def _failed(self, exc):
        self.stop.set()
        with self.lock:
            self.state.update(phase='interrupted' if isinstance(exc,InterruptedError) else 'error',
                              needs_retry=True,message=str(exc)[:300] or '备份未完成，保留已校验文件，稍后自动重试。')
            self.retry_at=time.time()+60

    def _run(self):
        try:
            name,folder=self._begin()
            # Small bounded pool: file contents copy without holding the archive-wide disk lock.
            iterator=iter(self.entries)
            def copy_worker():
                while not self.stop.is_set():
                    with self.lock:rel=next(iterator,None)
                    if rel is None:return
                    try:self._capture(rel)
                    except Exception as exc:self._failed(exc);return
            with ThreadPoolExecutor(max_workers=6,thread_name_prefix='backup-copy') as pool:
                list(pool.map(lambda _:copy_worker(),range(6)))
            if self.stop.is_set():raise InterruptedError(self.state.get('message','备份中断。'))
            with self.lock:
                if self.state['completed']!=len(self.entries):raise ValueError('备份文件数量不一致，未标记完成。')
                self.state.update(phase='verifying',message='文件复制完成，正在核对清单并提交快照。')
                self._flush(True)
                if self.conn.execute('pragma integrity_check').fetchone()[0]!='ok':raise ValueError('校验清单损坏。')
                if self.conn.execute('select count(*) from files').fetchone()[0]!=len(self.entries)+1:
                    raise ValueError('备份清单数量不一致。')
                manifest={'version':2,'snapshot':name,'started':self.state['started'],
                          'completed':datetime.now().astimezone().isoformat(timespec='seconds'),
                          'files':{},'bytes':self.state['bytes']}
                for p,sha,size,mtime,ctime in self.conn.execute('select path,sha,size,mtime,ctime from files order by path'):
                    manifest['files'][p]={'sha256':sha,'bytes':size,'source_mtime_ns':mtime,'source_ctime_ns':ctime}
                self.conn.close();self.conn=None
                (folder/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,separators=(',',':')),'utf-8')
                if not self.center.paired():raise OSError('F盘已断开。')
                final=safe(self.center.target,name)
                folder.rename(final)
                self.folder=final
                # A snapshot is complete only after the manifest and final directory exist.
                latest=safe(self.center.target,'latest.json.pending')
                latest.write_text(json.dumps(dict(folder=name,completed=manifest['completed'],bytes=self.state['bytes']),ensure_ascii=False),'utf-8')
                os.replace(latest,safe(self.center.target,'latest.json'))
                total_bytes=self.state['bytes']
            with self.center.db() as db:
                db.execute('insert into backups values(?,?,?)',(manifest['completed'],name,total_bytes))
            with self.lock:
                self.state.update(phase='done',message='增量备份已完成；新增文件已校验，未变文件复用已校验快照。',
                                  last_success=time.time(),last_folder=name,partial='',needs_retry=False)
                self.backed_serial=self.snapshot_serial
                self._save()
        except Exception as exc:
            self._failed(exc)
        finally:
            with self.lock:
                try:self._flush(True)
                except Exception:pass
                try:
                    if self.conn:self.conn.close()
                except Exception:pass
                try:self._save()
                except Exception:pass
                self.conn=None
                self.running=False
                self.entries={}
                self.candidates={}
