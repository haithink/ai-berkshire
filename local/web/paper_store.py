from pathlib import Path
from datetime import datetime,timezone,timedelta
from contextlib import contextmanager
import json,sqlite3
HOME=Path('D:/InvestmentData/PaperPortfolio')
DB=HOME/'paper.sqlite3'
BJT=timezone(timedelta(hours=8))
def now():return datetime.now(BJT)
def encode(x):return json.dumps(x,ensure_ascii=False,allow_nan=False,separators=(',',':'))
@contextmanager
def db(path=DB):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    con=sqlite3.connect(path,timeout=15)
    con.row_factory=sqlite3.Row
    con.execute('pragma journal_mode=wal')
    try:
        yield con
        con.commit()
    except:
        con.rollback();raise
    finally:con.close()
def schema(path=DB):
    with db(path) as c:
        c.executescript("""
        create table if not exists meta(key text primary key,value text);
        create table if not exists cohorts(id text primary key,name text,kind text,created text,capital integer,rule text);
        create table if not exists picks(cohort text,code text,name text,exchange text,kind text,weight real,reason text, primary key(cohort,code));
        create table if not exists bars(code text,day text,body text,seen text,primary key(code,day));
        create table if not exists sessions(day text primary key);
        create table if not exists nav(cohort text,day text,body text,primary key(cohort,day));
        create table if not exists orders(cohort text,code text,day text,body text,primary key(cohort,code));
        create table if not exists observations(day text primary key,body text);
        create table if not exists events(id integer primary key,at text,level text,message text);
        """)
def put(c,key,x):c.execute('insert or replace into meta values(?,?)',(key,encode(x)))
def get(c,key,default=None):
    x=c.execute('select value from meta where key=?',(key,)).fetchone()
    return json.loads(x[0]) if x else default
def event(c,level,message):c.execute('insert into events(at,level,message) values(?,?,?)',(now().isoformat(timespec='seconds'),level,message[:500]))
