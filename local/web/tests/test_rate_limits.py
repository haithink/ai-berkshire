"""No network or production files: simulate rolling windows and adaptive recovery."""
import pathlib,sqlite3,sys,unittest
from unittest.mock import patch
work=pathlib.Path(__file__).resolve().parent
web=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(web))
import lxr_rate as rate

class RollingTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.executescript('create table calls(id integer primary key,ts real,kind text);'+rate.SCHEMA)
        self.db.execute('insert into throttle values(1,0)')
        self.p=rate.Pace()
    def test_under_published_limits(self):
        self.assertLess(rate.MAX_SECOND,rate.OFFICIAL_SECOND)
        self.assertLess(rate.MAX_MINUTE,rate.OFFICIAL_MINUTE)
        self.assertEqual(rate.WORKERS,8)
    def test_many_requests_always_respect_both_windows(self):
        self.db.execute('update pacing set rate=?',(rate.MAX_SECOND,))
        now=1000.;sent=[]
        for _ in range(1900):
            delay,_=self.p.delay(self.db,now,now)
            now+=max(0,delay)+.000001
            with patch.object(rate.time,'time',return_value=now),patch.object(rate.time,'monotonic',return_value=now):
                self.assertEqual(self.p.reserve(self.db,'test'),0)
            self.p.last_start=now
            sent.append(now)
            self.assertLessEqual(sum(x>now-1 for x in sent),rate.MAX_SECOND)
            self.assertLessEqual(sum(x>now-60 for x in sent),rate.MAX_MINUTE)
    def test_restart_cannot_burst_past_minute(self):
        now=1000.
        self.db.executemany('insert into calls(ts,kind) values(?,?)',[(now-40,'test')]*rate.MAX_MINUTE)
        self.assertGreaterEqual(rate.Pace().delay(self.db,now,0)[0],20)
    def test_recovery_caps_at_target_old_responses_do_not_accelerate(self):
        for _ in range(10000):self.p.success(self.db,0)
        self.assertEqual(self.p.status(self.db)['rate'],15)
        self.p.slow(self.db,0,90)
        for _ in range(1000):self.p.success(self.db,0)
        status=self.p.status(self.db)
        self.assertEqual(status['rate'],3)
        self.assertGreaterEqual(status['cooldown'],89)
        self.assertEqual(status['lastError'],'429')

if __name__=='__main__':unittest.main()
