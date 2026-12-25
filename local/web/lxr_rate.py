"""Shared rolling limits and adaptive recovery for the local Lixinger download queue."""
import math
import time

WORKERS=8
NORMAL=10
# Official /open/api/precaution verified 2026-12-24: 36/sec and 1000/min.
# Leave headroom for timing variation and other legitimate uses of the same account.
MAX_SECOND=15
MAX_MINUTE=900
OFFICIAL_SECOND=36
OFFICIAL_MINUTE=1000
RECOVERY=3
SCHEMA="""
create table if not exists throttle(id integer primary key,until real);
create table if not exists pacing(
 id integer primary key,rate integer not null,streak integer not null,penalty integer not null,
 last_issue text not null,fail_at real not null
);
insert or ignore into pacing values(1,10,0,0,'',0);
create table if not exists reconnect(id integer primary key,probe integer,reason text);
-- Only migrate legacy local 15/60-minute network delays. Keep provider limits intact.
update throttle set until=(select fail_at+300 from pacing where id=1)
where id=1 and not exists(select 1 from reconnect)
and exists(select 1 from pacing p where p.id=1 and p.last_issue='network' and p.penalty=0
  and (abs(throttle.until-p.fail_at-900)<5 or abs(throttle.until-p.fail_at-3600)<5));
insert or ignore into reconnect select 1,case when streak=0 and rate=3 and fail_at>0 then 1 else 0 end,'' from pacing where id=1;
"""


class Pace:
    """All methods run under the center lock. Persist limits before releasing a request."""
    def __init__(self):
        self.last_start=None
        self.generation=0
        self.failures=0
        self.busy=0

    def delay(self,db,now,mono):
        rate=db.execute('select rate from pacing where id=1').fetchone()[0]
        last=db.execute('select until from throttle where id=1').fetchone()
        delay=max(0,last[0]-now if last else 0)
        if self.last_start is not None:
            delay=max(delay,self.last_start+1/rate-mono)
        # Index lookups include traffic immediately before a restart or job transition.
        for ceiling,seconds in ((MAX_SECOND,1),(MAX_MINUTE,60)):
            oldest=db.execute('select ts from calls order by ts desc limit 1 offset ?',(ceiling-1,)).fetchone()
            if oldest:delay=max(delay,oldest[0]+seconds+.003-now)
        return delay,rate

    def reserve(self,db,kind):
        if self.busy and db.execute('select probe from reconnect where id=1').fetchone()[0]:
            return .15
        delay,rate=self.delay(db,time.time(),time.monotonic())
        if delay>0:return delay
        stamp=time.time()
        db.execute('insert or replace into throttle values(1,?)',(stamp+1/rate,))
        db.execute('insert into calls(ts,kind) values(?,?)',(stamp,kind))
        return 0

    def success(self,db,generation):
        # Responses that were already in flight before a throttle cannot speed up recovery.
        if generation!=self.generation:return
        self.failures=0
        if db.execute('select probe from reconnect where id=1').fetchone()[0]:
            db.execute('update reconnect set probe=0 where id=1')
        rate,ok=db.execute('select rate,streak from pacing where id=1').fetchone()
        if rate>=MAX_SECOND:return
        ok+=1
        if ok>=(60 if rate<NORMAL else 300):
            rate+=1
            ok=0
        db.execute('update pacing set rate=?,streak=?,penalty=case when ?>=10 then 0 else penalty end where id=1',
                   (rate,ok,rate))

    def slow(self,db,generation,header=None,reason='',retry_after=0):
        now=time.time()
        rate,penalty,prior=db.execute('select rate,penalty,last_issue from pacing where id=1').fetchone()
        fresh=generation==self.generation
        if fresh:
            self.generation+=1
            self.failures+=1
        if header is not None:
            if fresh or prior!='429':penalty=min(5,penalty+1)
            wait=max(header,60*2**max(0,penalty-1))
            rate=RECOVERY
            issue='429'
        else:
            if not fresh:return
            rate=max(RECOVERY,rate//2)
            wait=(5,20,60)[min(2,self.failures-1)]
            issue='network'
        wait=max(wait,retry_after)
        db.execute('update reconnect set probe=1,reason=? where id=1',(reason,))
        db.execute('update pacing set rate=?,streak=0,penalty=?,last_issue=?,fail_at=? where id=1',
                   (rate,penalty,issue,now))
        db.execute('update throttle set until=max(until,?) where id=1',(now+wait,))

    def status(self,db):
        stamp=time.time()
        rate,reason,at=db.execute('select rate,last_issue,fail_at from pacing where id=1').fetchone()
        row=db.execute('select until from throttle where id=1').fetchone()
        wait=row[0]-stamp if row else 0
        second=db.execute('select count(*) from calls where ts>?',(stamp-1,)).fetchone()[0]
        probe,detail=db.execute('select probe,reason from reconnect where id=1').fetchone()
        return dict(rate=rate,limit=MAX_SECOND,minuteLimit=MAX_MINUTE,workers=WORKERS,inFlight=self.busy,
                    officialSecondLimit=OFFICIAL_SECOND,officialMinuteLimit=OFFICIAL_MINUTE,
                    retryAt=row[0] if row and wait>0.5 else None,probing=bool(probe),detail=detail,
                    lastError=reason,lastErrorAt=at,perSecond=second,cooldown=math.ceil(wait) if wait>0.5 else 0)
