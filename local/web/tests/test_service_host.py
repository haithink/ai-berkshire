"""Offline service recovery tests, no production ports, downloads or stop requests."""
import sys,unittest,time,tempfile
from pathlib import Path
from unittest.mock import patch, Mock
from contextlib import ExitStack
here=Path(__file__).parent.resolve()
web=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(web))
import service_host as h,server as s

class Tests(unittest.TestCase):
 def setUp(self):
  stack=ExitStack()
  self.addCleanup(stack.close)
  self.root=Path(stack.enter_context(tempfile.TemporaryDirectory(dir=here)))
  stack.enter_context(patch.multiple(h,WEB=self.root,RUNTIME=self.root,OFF=self.root/'stopped',RESTART=self.root/'restart',LOG=self.root/'service.log',HEARTBEAT=self.root/'beat.json'))
  stack.enter_context(patch.multiple(s,market_research=Mock(),MANAGED=True,draining=False,posting=0,disk_wait=False,center=Mock(active=None,chain=[])))
 def test_manual_stop(self):
  h.command('stop')
  with patch.object(h,'monitor') as monitor:
   h.watch()
   self.assertEqual(h.stop_request(),'stop')
   monitor.assert_not_called()
 def test_sleep(self):
  server=s.LocalServer.__new__(s.LocalServer)
  server.checked=server.last_restore=time.time()-600
  server.service_actions()
  s.center.restore_queue.assert_called_once()
  server.service_actions()
  s.center.restore_queue.assert_called_once()
  s.center.active=51
  server.checked-=600
  server.service_actions()
  s.center.restore_queue.assert_called_once()
  s.market_research.tick.assert_not_called()
  server.market_owner=True
  server.checked-=600
  server.service_actions()
  s.market_research.tick.assert_called_once()
 def test_disk(self):
  s.center.check.side_effect=[OSError(),None]
  s.restore_downloads()
  self.assertTrue(s.disk_wait)
  s.center.restore_queue.assert_not_called()
  server=s.LocalServer.__new__(s.LocalServer)
  server.checked=server.last_restore=time.time()-35
  server.service_actions()
  self.assertFalse(s.disk_wait)
  s.center.restore_queue.assert_called_once()
 def test_draining(self):
  with patch.dict(s.skills.jobs,{'test':{'status':'running'}}):
   self.assertFalse(s.safe_to_stop())
  s.center.active='backup'
  self.assertFalse(s.safe_to_stop())
  s.center.active=51
  with s.paid:self.assertFalse(s.safe_to_stop())
  self.assertTrue(s.safe_to_stop())
 def test_port(self):
  with s.LocalServer((s.HOST,0),s.Handler) as first:
   with self.assertRaises(OSError):s.LocalServer(first.server_address,s.Handler)
 def test_backoff(self):
  self.assertEqual([h.retry_delay(k) for k in (1,2,3,4,5,6,7,100)],[5,10,20,40,80,160,300,300])
 def test_wait_before_restart(self):
  instance=s.LocalServer.__new__(s.LocalServer)
  instance.checked=instance.last_restore=0
  h.RESTART.touch()
  with patch.dict(s.skills.jobs,{'task':{'status':'running'}}):
   instance.service_actions()
   self.assertFalse(s.draining)
  instance.checked=0
  with self.assertRaises(s.StopRequested):instance.service_actions()
  self.assertTrue(s.draining)
 def test_monitor_already_running(self):
  with (self.root/'supervisor.lock').open('a+b') as file:
   h.msvcrt.locking(file.fileno(),h.msvcrt.LK_NBLCK,1)
   with patch.object(h,'monitor') as monitor:
    h.watch()
    monitor.assert_not_called()
 def test_adopt_running_server(self):
  def stop(_):raise InterruptedError
  with patch.object(h,'health',return_value=dict(app=h.APP,managed=True)),patch.object(h.subprocess,'Popen') as launch,patch.object(h.time,'sleep',stop):
   with self.assertRaises(InterruptedError):h.monitor()
   launch.assert_not_called()
   self.assertTrue(h.heartbeat())
 def test_child_crash(self):
  # Real throwaway subprocess exits 17 once. No live service is touched.
  (self.root/'server.py').write_text("from pathlib import Path\np=Path('once')\nif not p.exists():\n p.touch()\n raise SystemExit(17)\nPath('ok').touch()\nPath('stopped').touch()\n",encoding='ascii')
  sleep=time.sleep
  start=time.monotonic()
  def tick(n):
   if time.monotonic()-start>10:raise TimeoutError()
   sleep(.12)
  with patch.object(h,'health',return_value=None),patch.object(h.time,'sleep',tick):
   h.watch()
  self.assertTrue((self.root/'ok').exists())
  self.assertIn('退出码 17',h.LOG.read_text('utf-8'))
  self.assertFalse(h.HEARTBEAT.exists())
if __name__=='__main__':unittest.main(verbosity=2)
