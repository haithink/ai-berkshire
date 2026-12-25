"""Independent backup acceptance tests; only fictional TemporaryDirectory roots.

No real D/F data, downloader, service, or network is accessed by these tests.
"""
import hashlib
import importlib
import json
import os
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from contextlib import contextmanager, closing
from pathlib import Path
from unittest.mock import patch

WEB=Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WEB))


class FakeCenter:
    """Minimal actual-file/SQLite center; online flags model unplugged drives."""

    def __init__(self, sandbox):
        self.root = sandbox / 'source'
        self.target = sandbox / 'target'
        self.dir = self.root / 'Lixinger'
        self.meta = self.dir / 'index.sqlite3'
        self.parquet = self.dir / 'Parquet'
        self.parquet.mkdir(parents=True)
        self.target.mkdir()
        self.disk = threading.RLock()
        self.lock = threading.RLock()
        self.source_online = self.target_online = True
        self.check_calls = self.paired_calls = 0
        self.initialized = True
        self.active = None
        with self.db() as db:
            db.executescript('''
                CREATE TABLE inventory(
                    kind TEXT, code TEXT, lo TEXT, hi TEXT, n INTEGER,
                    bytes INTEGER, stamp TEXT, PRIMARY KEY(kind,code));
                CREATE TABLE pdf_queue(
                    code TEXT, url TEXT, filename TEXT, bytes INTEGER,
                    day TEXT, state TEXT, kind TEXT, title TEXT);
                CREATE TABLE backups(stamp TEXT, folder TEXT, bytes INTEGER);
                CREATE TABLE marker(value TEXT);
                INSERT INTO marker VALUES('point-A');
            ''')

    def check(self):
        self.check_calls += 1
        if not self.source_online or not self.root.is_dir():
            raise OSError('fictional source offline')

    def paired(self):
        self.paired_calls += 1
        return self.target_online and self.target.is_dir()

    @contextmanager
    def db(self):
        self.check()
        with self.lock:
            conn = sqlite3.connect(self.meta, timeout=5)
            conn.row_factory = sqlite3.Row
            try:
                with conn:
                    yield conn
            finally:
                conn.close()

    def add(self, code='600123', kind='candlestick', content=b'old-point-A', n=1):
        parts = ('index',kind.removeprefix('index-')) if kind.startswith('index-') else (kind,)
        path = self.parquet.joinpath(*parts, code+'.parquet')
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        with self.db() as db:
            db.execute('INSERT OR REPLACE INTO inventory VALUES(?,?,?,?,?,?,?)',
                       (kind,code,'2024-01-02','2024-01-02',n,len(content),'fixture'))
        return path

    def replace(self, manager, path, content=b'new-point-B'):
        """Match production store: locked before_write then atomic replacement."""
        with self.disk:
            manager.before_write(path)
            pending = path.with_suffix('.pending')
            pending.write_bytes(content)
            os.replace(pending, path)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tree_bytes(root):
    return {p.relative_to(root).as_posix():p.read_bytes()
            for p in root.rglob('*') if p.is_file()}


class BackupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='codex-backup-acceptance-')
        self.addCleanup(self.temp.cleanup)
        self.sandbox = Path(self.temp.name)
        self.center = FakeCenter(self.sandbox)
        self.module = importlib.import_module('data_backup')
        self.manager = self.module.BackupManager(self.center)
        self.addCleanup(lambda:self.manager.shutdown(timeout=5))

    def wait(self, manager=None):
        manager = manager or self.manager
        if manager.thread:
            manager.thread.join(timeout=10)
        self.assertFalse(manager.running,'backup worker did not finish')
        return manager.status()

    def start_done(self):
        self.assertIsInstance(self.manager.start(manual=True),dict)
        state=self.wait()
        self.assertEqual(state['phase'],'done',state)
        folder=self.center.target/state['last_folder']
        self.assertTrue(folder.is_dir())
        self.assertFalse(folder.name.endswith('.partial'))
        manifest=json.loads((folder/'manifest.json').read_text(encoding='utf8'))
        for rel,entry in manifest['files'].items():
            self.assertEqual(digest(folder/rel),entry['sha256'],rel)
            self.assertEqual((folder/rel).stat().st_size,entry['bytes'],rel)
        return folder,manifest

    def test_new_snapshot_sqlite_manifest_and_no_source_hardlink(self):
        source=self.center.add()
        index=self.center.add(code='CN5075',kind='index-price',content=b'fictional-index')
        self.center.add(code='600999',content=b'zero-inventory',n=0)
        folder,manifest=self.start_done()
        self.assertEqual((folder/'Parquet/candlestick/600123.parquet').read_bytes(),source.read_bytes())
        self.assertEqual((folder/'Parquet/index/price/CN5075.parquet').read_bytes(),index.read_bytes())
        self.assertNotIn('Parquet/candlestick/600999.parquet',manifest['files'])
        self.assertFalse(os.path.samefile(source,folder/'Parquet/candlestick/600123.parquet'))
        with closing(sqlite3.connect(folder/'index.sqlite3')) as db:
            self.assertEqual(db.execute('select value from marker').fetchone()[0],'point-A')
        with self.center.db() as db:
            self.assertEqual(db.execute('select count(*) from backups').fetchone()[0],1)

    def test_cow_preserves_point_and_postpoint_new_file_excluded(self):
        source=self.center.add(content=b'old-point-A')
        gate=threading.Event(); reached=threading.Event()
        original=self.manager._capture
        def held_capture(rel):
            if threading.current_thread().name.startswith('backup-copy'):
                reached.set()
                if not gate.wait(5):raise TimeoutError('test copy gate timed out')
            return original(rel)
        with patch.object(self.manager,'_capture',held_capture):
            try:
                self.manager.start(manual=True)
                self.assertTrue(reached.wait(5),'snapshot did not reach copy gate')
                partial=self.center.target/self.manager.status()['partial']
                self.assertTrue(partial.name.endswith('.partial'))
                self.assertFalse((partial/'manifest.json').exists())
                with self.center.disk:
                    self.center.replace(self.manager,source,b'new-point-B')
                    with self.center.db() as db:db.execute("update marker set value='point-B'")
                    self.center.add(code='600124',content=b'post-point-new')
            finally:
                gate.set()
            state=self.wait()
        self.assertEqual(state['phase'],'done',state)
        folder=self.center.target/state['last_folder']
        self.assertEqual((folder/'Parquet/candlestick/600123.parquet').read_bytes(),b'old-point-A')
        self.assertEqual(source.read_bytes(),b'new-point-B')
        self.assertFalse((folder/'Parquet/candlestick/600124.parquet').exists())
        with closing(sqlite3.connect(folder/'index.sqlite3')) as db:
            self.assertEqual(db.execute('select value from marker').fetchone()[0],'point-A')
            self.assertEqual(db.execute('select count(*) from inventory').fetchone()[0],1)

    def test_incremental_hardlink_reuse_and_previous_snapshot_unchanged(self):
        first=self.center.add(content=b'unchanged-A')
        second=self.center.add(code='600124',content=b'old-second')
        old,_=self.start_done(); old_bytes=tree_bytes(old)
        self.center.replace(self.manager,second,b'new-second')
        new,manifest=self.start_done()
        rel='Parquet/candlestick/600123.parquet'
        self.assertNotEqual(old,new)
        self.assertTrue(os.path.samefile(old/rel,new/rel))
        self.assertFalse(os.path.samefile(first,new/rel))
        self.assertGreaterEqual(self.manager.status()['reused'],1)
        self.assertEqual(tree_bytes(old),old_bytes)
        self.assertEqual((old/'Parquet/candlestick/600124.parquet').read_bytes(),b'old-second')
        self.assertEqual((new/'Parquet/candlestick/600124.parquet').read_bytes(),b'new-second')

    def test_offline_does_not_create_snapshot_or_other_target(self):
        self.center.add()
        self.center.target_online=False
        before=tree_bytes(self.sandbox)
        self.manager.tick()
        self.assertEqual(self.manager.status()['phase'],'offline')
        with self.assertRaises((ValueError,OSError)):self.manager.start(manual=True)
        self.assertFalse(self.manager.running)
        self.assertEqual(tree_bytes(self.sandbox),before)

    def test_before_write_failure_never_stops_source_and_partial_not_complete(self):
        source=self.center.add(content=b'point-A')
        gate=threading.Event(); reached=threading.Event()
        original=self.manager._capture
        def held_capture(rel):
            if threading.current_thread().name.startswith('backup-copy'):
                reached.set(); gate.wait(5)
                return original(rel)
            raise OSError('fictional F disk full')
        with patch.object(self.manager,'_capture',held_capture):
            try:
                self.manager.start(manual=True)
                self.assertTrue(reached.wait(5))
                self.center.replace(self.manager,source,b'point-B')
                self.assertEqual(source.read_bytes(),b'point-B')
            finally:gate.set()
            state=self.wait()
        self.assertIn(state['phase'],('error','interrupted'))
        self.assertEqual(state['last_success'],0)
        self.assertEqual(state['last_folder'],'')
        self.assertFalse((self.center.target/'latest.json').exists())
        self.assertTrue(any(p.name.endswith('.partial') for p in self.center.target.iterdir()))
        with self.center.db() as db:self.assertEqual(db.execute('select count(*) from backups').fetchone()[0],0)

    def test_source_offline_does_not_recreate_source_tree(self):
        self.center.source_online=False
        before=tree_bytes(self.sandbox)
        self.manager.tick()
        with self.assertRaises(OSError):self.manager.start(manual=True)
        self.assertEqual(tree_bytes(self.sandbox),before)

    def test_reuse_detects_corrupted_same_size_previous_file(self):
        self.center.add(content=b'original-bytes')
        old,_=self.start_done()
        previous=old/'Parquet/candlestick/600123.parquet'
        previous.write_bytes(b'corrupted-data')
        self.assertEqual(len(b'original-bytes'),len(b'corrupted-data'))
        self.manager.start(manual=True)
        state=self.wait()
        if state['phase']=='done':
            new=self.center.target/state['last_folder']
            manifest=json.loads((new/'manifest.json').read_text(encoding='utf8'))
            rel='Parquet/candlestick/600123.parquet'
            self.assertEqual(digest(new/rel),manifest['files'][rel]['sha256'],
                             'corrupt candidate was trusted and published with a false SHA')
            self.assertEqual((new/rel).read_bytes(),b'original-bytes')
        else:
            self.assertIn(state['phase'],('error','interrupted'))

    def test_interrupted_partial_reused_under_a_new_snapshot_point(self):
        self.center.add(content=b'verified-before-failure')
        self.center.add(code='600124',content=b'fail-once')
        first_done=threading.Event()
        original=self.manager._capture
        def fail_second(rel):
            if rel.endswith('600124.parquet'):
                if not first_done.wait(5):raise TimeoutError('first copy not reached')
                raise OSError('fictional device disconnect')
            try:return original(rel)
            finally:first_done.set()
        with patch.object(self.manager,'_capture',fail_second):
            self.manager.start(manual=True)
            interrupted=self.wait()
        self.assertIn(interrupted['phase'],('error','interrupted'))
        partial=self.center.target/interrupted['partial']
        self.assertTrue(partial.name.endswith('.partial'))
        self.assertFalse((partial/'manifest.json').exists())
        self.assertFalse((self.center.target/'latest.json').exists())
        rel='Parquet/candlestick/600123.parquet'
        self.assertEqual((partial/rel).read_bytes(),b'verified-before-failure')
        with self.center.db() as db:db.execute("update marker set value='point-B'")
        final,manifest=self.start_done()
        self.assertNotEqual(final.name,partial.name.removesuffix('.partial'))
        self.assertTrue(partial.is_dir(),'partial directory was automatically removed')
        self.assertTrue(os.path.samefile(partial/rel,final/rel))
        self.assertGreaterEqual(self.manager.status()['reused'],1)
        with closing(sqlite3.connect(final/'index.sqlite3')) as db:
            self.assertEqual(db.execute('select value from marker').fetchone()[0],'point-B')

    def test_before_write_waits_for_already_open_copy_then_source_proceeds(self):
        source=self.center.add(content=b'opened-old-version')
        hashing=threading.Event(); release=threading.Event()
        writing=threading.Event(); written=threading.Event(); errors=[]
        original=self.module.digest
        def gate_digest(path):
            if Path(path).name.endswith('.copying') and threading.current_thread().name.startswith('backup-copy'):
                hashing.set()
                if not release.wait(5):raise TimeoutError('test hashing gate timed out')
            return original(path)
        def writer():
            try:
                writing.set()
                self.center.replace(self.manager,source,b'replaced-new-version')
            except Exception as exc:errors.append(exc)
            finally:written.set()
        thread=None
        with patch.object(self.module,'digest',gate_digest):
            try:
                self.manager.start(manual=True)
                self.assertTrue(hashing.wait(5))
                thread=threading.Thread(target=writer,name='fixture-source-writer')
                thread.start()
                self.assertTrue(writing.wait(2))
                self.assertFalse(written.wait(.1),'source replaced while old file was still being copied')
            finally:release.set()
            if thread:thread.join(timeout=5)
            state=self.wait()
        self.assertFalse(errors,errors)
        self.assertTrue(written.is_set())
        self.assertEqual(state['phase'],'done',state)
        final=self.center.target/state['last_folder']
        self.assertEqual((final/'Parquet/candlestick/600123.parquet').read_bytes(),b'opened-old-version')
        self.assertEqual(source.read_bytes(),b'replaced-new-version')

    def test_pdf_inventory_identity_and_bytes_copied(self):
        self.center.add()
        filename='600123/fictional-filing.pdf'
        pdf=self.center.dir/'Filings'/filename
        pdf.parent.mkdir(parents=True)
        pdf.write_bytes(b'%PDF-fictional-local-test')
        with self.center.db() as db:
            db.execute('insert into pdf_queue(code,url,filename,bytes) values(?,?,?,?)',
                       ('600123','https://invalid.example/fixture',filename,pdf.stat().st_size))
        final,manifest=self.start_done()
        self.assertEqual((final/'Filings'/filename).read_bytes(),pdf.read_bytes())
        self.assertIn('Filings/'+filename,manifest['files'])

    def test_real_pdf_filename_includes_filings_prefix(self):
        self.center.add()
        filename='Filings/600123/abcdef0123456789.pdf'
        pdf=self.center.dir/filename
        pdf.parent.mkdir(parents=True)
        pdf.write_bytes(b'%PDF-fictional-prefixed-filename')
        with self.center.db() as db:
            db.execute('insert into pdf_queue(code,url,filename,bytes) values(?,?,?,?)',
                       ('600123','https://invalid.example/fixture',filename,pdf.stat().st_size))
        final,manifest=self.start_done()
        self.assertEqual((final/filename).read_bytes(),pdf.read_bytes())
        self.assertIn(filename,manifest['files'])
        self.assertFalse((final/'Filings/Filings').exists())

    def test_pdf_wrong_security_directory_rejected_not_published(self):
        self.center.add()
        filename='Filings/600999/wrong-code.pdf'
        pdf=self.center.dir/filename
        pdf.parent.mkdir(parents=True)
        pdf.write_bytes(b'%PDF-wrong-security')
        with self.center.db() as db:
            db.execute('insert into pdf_queue(code,url,filename,bytes) values(?,?,?,?)',
                       ('600123','https://invalid.example/fixture',filename,pdf.stat().st_size))
        self.manager.start(manual=True)
        state=self.wait()
        self.assertIn(state['phase'],('error','interrupted'))
        self.assertEqual(state['last_success'],0)
        self.assertFalse((self.center.target/'latest.json').exists())
        self.assertEqual(pdf.read_bytes(),b'%PDF-wrong-security')


if __name__ == '__main__':
    unittest.main(verbosity=2)
