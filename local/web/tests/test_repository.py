import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from pathlib import Path
from contextlib import contextmanager,closing
import tempfile,threading,sqlite3,json,os,unittest,hashlib
import repository_backup as rb
class Center:
    def __init__(self,root):
        self.root=root/'source';self.target=root/'target';self.dir=self.root/'Lixinger';self.parquet=self.dir/'Parquet'
        self.parquet.mkdir(parents=True);self.target.mkdir();self.meta=self.dir/'index.sqlite3'
        self.disk=threading.RLock();self.lock=threading.RLock();self.active=None
        with self.db() as c:c.executescript('create table inventory(kind,code,bytes,n);create table pdf_queue(bytes);create table backups(stamp,folder,bytes);create table marker(value);insert into marker values("A");')
    def paired(self):return self.target.exists()
    def check(self):
        if not self.root.exists():raise OSError('source unavailable')
    @contextmanager
    def db(self):
        with self.lock:
            c=sqlite3.connect(self.meta)
            try:
                with c:yield c
            finally:c.close()
@unittest.skipUnless(rb.backup_secret.TOOL.is_file() and rb.backup_secret.PASSWORD.is_file(), 'Restic installation and local credential required')
class Test(unittest.TestCase):
    def test_backup_increment_restore(self):
        with tempfile.TemporaryDirectory(prefix='repository-backup-test-') as name:
            root=Path(name);c=Center(root)
            a=c.parquet/'candlestick/600000.parquet';a.parent.mkdir()
            blob=os.urandom(2*1024*1024);a.write_bytes(blob)
            b=a.with_name('000001.parquet');b.write_bytes(blob)
            (a.parent/'600000.pending').write_text('must not back up')
            with c.db() as con:con.executemany('insert into inventory values(?,?,?,1)',[('candlestick','600000',len(blob)),('candlestick','000001',len(blob))])
            m=rb.BackupManager(c)
            m.state.update(started='fixture',phase='preparing')
            m.running=True;m._run()
            self.assertEqual(m.state['phase'],'done',m.state['message'])
            self.assertEqual(m.state['reused'],0)
            first=m.state['last_snapshot']
            self.assertGreater(m.state['addedBytes'],len(blob))
            self.assertLess(m.state['addedBytes'],2*len(blob))
            with c.db() as con:con.execute('update marker set value="B"')
            m.running=True;m.state.update(started='fixture-B');m._run()
            self.assertEqual(m.state['phase'],'done',m.state['message'])
            self.assertGreaterEqual(m.state['reused'],2)
            self.assertLess(m.state['addedBytes'],len(blob))
            snaps=json.loads(m._command(['snapshots','--json']))
            self.assertEqual(len(snaps),2)
            restored=root/'restored'
            data_path='/'+c.parquet.as_posix().replace(':','')
            meta_path='/'+m.stage.as_posix().replace(':','')
            m._command(['restore',m.state['last_snapshot']+':'+data_path,'--target',str(restored/'data'),'--verify'])
            m._command(['restore',m.state['last_snapshot']+':'+meta_path,'--target',str(restored/'metadata'),'--verify'])
            actual=list(restored.rglob('600000.parquet'))
            self.assertEqual(len(actual),1)
            self.assertEqual(actual[0].read_bytes(),blob)
            self.assertFalse(list(restored.rglob('*.pending')))
            meta=list(restored.rglob('index.sqlite3'))
            self.assertEqual(len(meta),1)
            with closing(sqlite3.connect(meta[0])) as con:
                self.assertEqual(con.execute('select value from marker').fetchone()[0],'B')
                self.assertEqual(con.execute('pragma quick_check').fetchone()[0],'ok')
            latest=m.state['last_snapshot'];m.stop.set();m.running=True;m._run()
            self.assertEqual(m.state['phase'],'interrupted')
            self.assertEqual(m.state['last_snapshot'],latest)
            self.assertEqual(len(snaps),2)
            print('PASS first',first[:8],'incremental',latest[:8],'reused',m.state['reused'],'added',m.state['addedBytes'])
if __name__=='__main__':unittest.main(verbosity=2)
