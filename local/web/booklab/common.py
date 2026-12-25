from pathlib import Path
import sys,os,json,time,sqlite3
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE.parent/n) for n in ('data_vendor','backtest_vendor')]
import duckdb,numpy as np,pandas as pd
ROOT=Path('D:/InvestmentData')
P=ROOT/'Lixinger/Parquet'
OUT=ROOT/'Backtests/BookLab'
CACHE=OUT/'cache'
for t in [OUT,CACHE]:t.mkdir(parents=True,exist_ok=True)
def connect():
    return duckdb.connect(config={'threads':6,'memory_limit':'6GB','temp_directory':str(CACHE/'scratch')})
def meta():
    with sqlite3.connect('file:'+str(P.parent.as_posix())+'/index.sqlite3?mode=ro',uri=True) as db:
        names=dict(db.execute("select code,name from companies"))
        return {c:(i,r,names.get(c) or json.loads(b or '{}').get('name',c)) for c,i,r,b in db.execute("select code,ipo,retired,body from expansion_stocks")}
def log(*a):print(time.strftime('%H:%M:%S'),*a,flush=True)
def tab(key):return "'"+(CACHE/(key+'.parquet')).as_posix()+"'"
