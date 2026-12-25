"""Independent fictional-data acceptance tests. No real files/DB/network are written."""
import copy
import json
import math
import sqlite3
import sys
import threading
import unittest
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

WEB=Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WEB))
import backtesting
from backtesting import bars, catalog, config, paths
from backtesting.broker import Broker
from backtesting.engine import simulate
from backtesting.strategies import Context, initialize, handle_data, history, order_target_value

def bar(day, close=10., opening=None, **extra):
    opening = close if opening is None else opening
    return dict(date=day, open=opening, close=close,
                high=max(opening,close)+.1, low=min(opening,close)-.1,
                volume=100000., amount=0., **extra)

def sequence(prices, first='2024-01-02'):
    first = date.fromisoformat(first)
    return [bar(str(first+timedelta(days=i)), float(p)) for i,p in enumerate(prices)]

def params(**kw):
    p = dict(codes=['600123'], start='2024-01-02',end='2024-01-07',
             fast=2,slow=3,lookback=2,initial_cash=10000)
    p.update(kw)
    return config.validate(p)

class Lock:
    def __init__(self): self.inner=threading.RLock(); self.depth=0
    def __enter__(self): self.inner.acquire(); self.depth+=1; return self
    def __exit__(self,*args): self.depth-=1; self.inner.release()

class FictionalCenter:
    """A fixed local file map; preserves read_parquet binding/locking contract."""
    def __init__(self):
        self.dir = WEB/'backtesting'/'__virtual_no_directory__'
        self.parquet=self.dir/'Parquet'
        self.disk=Lock(); self.files={}; self.inventory=[]
        self.companies={}; self.indexes={}; self.calls=0
    def add(self,kind,code,items):
        if kind.startswith('index-'):
            parts=('index',kind.removeprefix('index-'),code+'.parquet')
        else: parts=(kind,code+'.parquet')
        path=str(self.parquet.joinpath(*parts))
        rows=[(b['date'],json.dumps(b,allow_nan=True),i) for i,b in enumerate(items)]
        self.files[path]=rows
        days=[b['date'] for b in items]
        self.inventory.append(dict(kind=kind,code=code,lo=min(days) if days else None,
                                   hi=max(days) if days else None,n=len(items)))
    def stock(self,items,code='600123',raw=None):
        self.companies[code]='Fictional company'
        self.add('price-fc',code,items)
        if raw is None:
            raw=copy.deepcopy(items)
            for b in raw:
                for k in ('open','close','high','low'): b[k]*=3
        self.add('candlestick',code,raw)
    def index(self,items,code='000300',kind='index-price'):
        self.indexes[code]='Fictional index'; self.add(kind,code,items)
    def sql(self):
        assert self.disk.depth>0, 'SQL outside disk lock'
        return self
    def execute(self,sql,args):
        assert self.disk.depth>0
        assert sql == 'SELECT day,body FROM read_parquet(?) WHERE day>=? AND day<=? ORDER BY day,pos LIMIT 5401'
        path,lo,hi=args
        if path not in self.files: raise OSError('missing fictional file')
        rows=self.files[path]
        if isinstance(rows,Exception): raise rows
        self.answer=[(day,body) for day,body,pos in sorted(rows,key=lambda r:(r[0],r[2]))
                     if lo<=day<=hi][:5401]
        self.calls+=1
        return self
    def fetchall(self): return self.answer

class CoreTests(unittest.TestCase):
    def setUp(self):
        self.center=FictionalCenter()
        self.meta_patch=patch.object(catalog,'metadata',self.metadata)
        self.meta_patch.start()
        self.addCleanup(self.meta_patch.stop)
    def metadata(self,c):
        self.assertGreater(c.disk.depth,0)
        return c.companies,c.indexes,c.inventory
    def run_local(self,**kw):
        with patch.object(Path,'is_file',lambda p:str(p) in self.center.files):
            return backtesting.run_backtest(params(**kw),center=self.center)
    def assets(self):
        with patch.object(Path,'is_file',lambda p:str(p) in self.center.files):
            return backtesting.list_assets(self.center)
    def read(self,kind='price-fc',code='600123',index=False):
        parts=('index',kind.removeprefix('index-'),code+'.parquet') if index else (kind,code+'.parquet')
        with patch.object(Path,'is_file',lambda p:str(p) in self.center.files):
            return bars.read_rows(self.center,parts,'2023-01-01','2025-12-31',index=index)

    def test_public_schema_and_adjusted_only(self):
        self.center.stock(sequence([10,10,10,11,12,12]))
        r=self.run_local()
        self.assertEqual(set(r),{'summary','equity','trades','orders','warnings','data','strategy','provenance'})
        self.assertAlmostEqual(r['trades'][0]['price'],10*1.0005)
        self.assertEqual(set(r['equity'][0]),{'date','equity','cash','position_value','benchmark'})
        self.assertEqual(r['data']['price_mode'],'forward_adjusted')
        self.assertEqual(r['summary']['units']['total_return'],'fraction')
        self.assertEqual(r['provenance']['implementer'],'DeepSeek')
        json.dumps(r,allow_nan=False)
        self.assertEqual(self.center.disk.depth,0)

    def test_next_open_no_same_day_fill(self):
        bs=sequence([10,12,13,14,15,16]); bs[1]=bar(bs[1]['date'],12,opening=11)
        self.center.stock(bs)
        t=self.run_local()['trades'][0]
        self.assertEqual(t['signal_date'],'2024-01-02'); self.assertEqual(t['date'],'2024-01-03')
        self.assertAlmostEqual(t['price'],11*1.0005)

    def test_future_mutation_does_not_change_past(self):
        for strategy in ('buy_hold','ma_cross','breakout'):
            with self.subTest(strategy=strategy):
                p=params(strategy=strategy,commission_bps=0,min_commission=0,slippage_bps=0)
                a=sequence([10,10,11,12,13,14]); b=copy.deepcopy(a)
                b[-1]=bar(b[-1]['date'],999)
                ra=simulate(p,a,[],[]); rb=simulate(p,b,[],[])
                self.assertEqual(ra['equity'][:-1],rb['equity'][:-1])
                self.assertEqual(ra['trades'],rb['trades'])
                self.assertEqual(ra['orders'][:-1],rb['orders'][:-1])

    def test_ma_history_not_double_appended(self):
        r=simulate(params(strategy='ma_cross'),sequence([10,11,12]),[],[])
        self.assertEqual(len(r['trades']),0)
        self.assertEqual(len(r['orders']),1)
        self.assertEqual(r['orders'][0]['signal_date'],'2024-01-04')
        self.assertEqual(r['orders'][0]['reason'],'end_of_data_no_next_bar')

    def test_warmup_available_without_trading(self):
        bs=sequence([10,11,12,13,14,15],first='2023-12-30')
        self.center.stock(bs)
        r=self.run_local(strategy='ma_cross',start='2024-01-02',end='2024-01-04')
        self.assertEqual(r['data']['warmup_bars'],3)
        self.assertEqual(r['orders'][0]['signal_date'],'2024-01-02')
        self.assertEqual(r['trades'][0]['date'],'2024-01-03')
        self.assertFalse(any('insufficient warmup' in w for w in r['warnings']))

    def test_last_signal_unfilled_and_no_forced_exit(self):
        r=simulate(params(),sequence([10]),[],[])
        self.assertEqual(r['trades'],[])
        self.assertEqual(r['orders'][0]['status'],'pending')
        self.assertEqual(r['summary']['final_equity'],10000)
        r=simulate(params(),sequence([10,10]),[],[])
        self.assertGreater(r['summary']['final_quantity'],0)
        self.assertEqual(len(r['trades']),1)

    def test_ma_no_trade_and_empty_order_list(self):
        self.center.stock(sequence([15,14,13,12,11,10]))
        r=self.run_local(strategy='ma_cross')
        self.assertEqual(r['trades'],[]); self.assertEqual(r['orders'],[])
        self.assertEqual(r['summary']['total_return'],0)
        self.assertIsNone(r['summary']['sharpe'])

    def test_max_position_zero(self):
        self.center.stock(sequence([10]*6))
        r=self.run_local(max_position=0)
        self.assertEqual(r['orders'],[])

    def test_missing_bar_skips_suspended_day(self):
        self.center.stock([bar('2024-01-02'),bar('2024-01-05')])
        r=self.run_local()
        self.assertEqual(r['trades'][0]['date'],'2024-01-05')
        self.assertEqual([b['date'] for b in r['equity']],['2024-01-02','2024-01-05'])

    def test_unmatched_raw_date_removed(self):
        adj=sequence([10]*6); self.center.stock(adj,raw=[adj[0],*adj[2:]])
        r=self.run_local()
        self.assertFalse(r['data']['raw_date_match'])
        self.assertEqual(r['trades'][0]['date'],'2024-01-04')
        self.assertTrue(any('date sets differ' in w for w in r['warnings']))

    def test_zero_volume_zero_price_nonfinite_and_invalid_date_dropped(self):
        bs=sequence([10]*6)
        bs[1]['volume']=0; bs[2]['open']=0; bs[3]['close']=float('nan')
        self.center.stock(bs)
        r=self.run_local()
        self.assertEqual(r['trades'][0]['date'],'2024-01-06')
        self.assertGreaterEqual(r['data']['invalid_bars'],6)

    def test_security_identity_stock_index_optional(self):
        for key in ('stockCode','indexCode'):
            with self.subTest(key=key):
                self.center=FictionalCenter()
                bs=sequence([10,11]); bs[0][key]='600999'; bs[1][key]='600123'
                self.center.stock(bs)
                out,bad=self.read()
                self.assertEqual(bad,1); self.assertEqual(len(out),1)
        self.center=FictionalCenter()
        self.center.index([dict(date='2024-01-02',close=10,indexCode='CN5082')],code='CN5075')
        self.assertEqual(self.read('index-price','CN5075',index=True),([],1))

    def test_body_date_and_bad_range_rejected(self):
        self.center.stock(sequence([10]*3))
        key=str(self.center.parquet/'price-fc'/'600123.parquet')
        self.center.files[key][0]=('2024-01-02',json.dumps(bar('2024-01-03')),0)
        bad=bar('2024-01-03'); bad['high']=1
        self.center.files[key][1]=('2024-01-03',json.dumps(bad),1)
        rows,n=self.read(); self.assertEqual(n,2); self.assertEqual(len(rows),1)

    def test_duplicate_day_rejected(self):
        self.center.stock([bar('2024-01-02'),bar('2024-01-02')])
        with self.assertRaisesRegex(ValueError,'duplicate'): self.run_local()

    def test_no_usable_bars_rejected(self):
        bs=sequence([10]); bs[0]['volume']=0
        self.center.stock(bs)
        with self.assertRaises(ValueError): self.run_local()

    def test_no_local_stock_missing_file_or_price_mode(self):
        with self.assertRaises(ValueError): self.run_local()
        self.center.companies['600123']='Fictional'
        self.center.add('candlestick','600123',sequence([10]))
        a=self.assets(); self.assertFalse(a[0]['tradable'])
        with self.assertRaises(ValueError): self.run_local()
        self.center.add('price-fc','600123',sequence([10]))
        del self.center.files[str(self.center.parquet/'price-fc'/'600123.parquet')]
        with self.assertRaises(ValueError): self.run_local()

    def test_benchmark_missing_warns_and_continues(self):
        self.center.stock(sequence([10]*6))
        r=self.run_local(benchmark='000300')
        self.assertTrue(all(b['benchmark'] is None for b in r['equity']))
        self.assertTrue(any('benchmark' in w for w in r['warnings']))
        self.assertEqual(len(r['trades']),1)

    def test_benchmark_namespaces_and_alphanumeric(self):
        for code in ('000300','1234567','H30269','CN5075','CN5082'):
            with self.subTest(code=code):
                self.center=FictionalCenter(); self.center.stock(sequence([10]*6))
                self.center.index([dict(date='2024-01-02',close=100),dict(date='2024-01-03',close=110)],code)
                r=self.run_local(benchmark=code)
                self.assertAlmostEqual(r['equity'][0]['benchmark'],10000)
                self.assertAlmostEqual(r['equity'][1]['benchmark'],11000)
                idx=next(a for a in self.assets() if a['asset_type']=='index')
                self.assertFalse(idx['tradable']); self.assertTrue(idx['benchmark_only'])
                with self.assertRaises(ValueError): self.run_local(codes=[code])

    def test_index_and_stock_same_code_are_separate(self):
        self.center.stock(sequence([10]*6),code='000001')
        self.center.index([dict(date='2024-01-02',close=100),dict(date='2024-01-03',close=120)],'000001')
        r=self.run_local(codes=['000001'],benchmark='000001')
        self.assertAlmostEqual(r['trades'][0]['price'],10.005)
        self.assertAlmostEqual(r['equity'][1]['benchmark'],12000)
        self.assertEqual(len(self.assets()),2)

    def test_benchmark_total_return_preferred_and_corrupt_fallback(self):
        self.center.stock(sequence([10]*6))
        self.center.index([dict(date='2024-01-02',close=100)],kind='index-total-return')
        self.center.index([dict(date='2024-01-02',close=200)])
        self.assertEqual(self.run_local(benchmark='000300')['data']['benchmark_source'],'total_return')
        self.center.files[str(self.center.parquet/'index'/'total-return'/'000300.parquet')]=OSError('corrupt')
        r=self.run_local(benchmark='000300')
        self.assertEqual(r['data']['benchmark_source'],'price')
        self.assertTrue(any('dividends' in w for w in r['warnings']))

    def test_late_benchmark_no_future_backfill(self):
        self.center.stock(sequence([10]*6))
        self.center.index([dict(date='2024-01-04',close=100),dict(date='2024-01-06',close=110)])
        r=self.run_local(benchmark='000300')
        bm=[x['benchmark'] for x in r['equity']]
        self.assertEqual(bm[:2],[None,None]); self.assertEqual(bm[2:4],[10000,10000])
        self.assertAlmostEqual(bm[4],11000)

    def test_history_thin_api_and_breakout(self):
        c=Context(params(strategy='breakout')); initialize(c)
        for b in sequence([10,10,11]): handle_data(c,b)
        self.assertEqual(history(c,2),[10,11])
        self.assertEqual(c._target,9500)
        c.quantity=900; c._target=None
        handle_data(c,bar('2024-01-05',8))
        self.assertEqual(c._target,0)
        order_target_value(c,100); self.assertEqual(c._target,100)
        with self.assertRaises(ValueError): order_target_value(c,float('inf'))

    def test_query_bar_limit(self):
        bs=sequence([10]*5401,first='2010-01-01')
        self.center.stock(bs)
        with patch.object(Path,'is_file',lambda p:str(p) in self.center.files):
            with self.assertRaisesRegex(ValueError,'too many'):
                bars.read_rows(self.center,('price-fc','600123.parquet'),'2010-01-01','2025-01-01')

    def test_requested_trading_day_limit(self):
        self.center.stock(sequence([10]*5001,first='2010-01-01'))
        with self.assertRaisesRegex(ValueError,'too many bars'):
            self.run_local(start='2010-01-01',end='2024-01-01')

    def test_missing_parquet_and_malformed_day_body(self):
        self.assertEqual(self.read(),([],0))
        self.center.stock(sequence([10]*4))
        key=str(self.center.parquet/'price-fc'/'600123.parquet')
        self.center.files[key][0]=('2024-01-02','invalid-json',0)
        self.center.files[key][1]=('2024-01-03','[]',1)
        self.center.files[key][2]=('2024-02-31',json.dumps(bar('2024-02-31')),2)
        out,n=self.read(); self.assertEqual(n,3); self.assertEqual(len(out),1)

    def test_breakout_exit_executes_next_open(self):
        bs=sequence([10,10,11,12,8,7])
        r=simulate(params(strategy='breakout'),bs,[],[])
        self.assertEqual([t['side'] for t in r['trades']],['buy','sell'])
        self.assertEqual(r['trades'][1]['signal_date'],'2024-01-06')
        self.assertEqual(r['trades'][1]['date'],'2024-01-07')

class BrokerTests(unittest.TestCase):
    def order(self,value,day='2024-01-01',oid=1):
        return dict(id=oid,signal_date=day,target_value=value,status='pending')
    def test_cost_oracle_and_round_lots(self):
        b=Broker(params()); o=self.order(9500); b.execute(o,bar('2024-01-02'),10)
        self.assertEqual(b.quantity,900); self.assertEqual(o['quantity']%100,0)
        expected_buy=900*10.005
        self.assertAlmostEqual(b.cash,10000-expected_buy-5)
        self.assertEqual(b.trades[0]['stamp_tax'],0)
        o=self.order(0,day='2024-01-02',oid=2); b.execute(o,bar('2024-01-03'),10)
        sell=900*9.995
        self.assertAlmostEqual(b.cash,10000-expected_buy-5+sell-5-sell*.0005)
        self.assertEqual(b.quantity,0)
        m=config.metrics([dict(equity=b.cash)],b.trades,10000)
        self.assertAlmostEqual(m['total_cost'],10+sell*.0005+9)
    def test_affordability_and_cash_never_negative(self):
        for cash in (100,1001,10000,100000):
            for fee in (0,5,999):
                with self.subTest(cash=cash,fee=fee):
                    b=Broker(params(initial_cash=cash,min_commission=fee,max_position=1))
                    o=self.order(cash); b.execute(o,bar('2024-01-02'),10)
                    self.assertGreaterEqual(b.cash,0); self.assertEqual(b.quantity%100,0)
    def test_t_plus_one_rejection_and_next_day_sale(self):
        b=Broker(params()); b.execute(self.order(9500),bar('2024-01-02'),10)
        sell=self.order(0); b.execute(sell,bar('2024-01-02'),10)
        self.assertEqual(sell['reason'],'t_plus_1')
        sell=self.order(0,day='2024-01-02'); b.execute(sell,bar('2024-01-03'),10)
        self.assertEqual(sell['status'],'filled')
    def test_odd_lot_full_sale(self):
        b=Broker(params()); b.quantity=157; b.bought_date='2024-01-01'
        o=self.order(0); b.execute(o,bar('2024-01-02'),10)
        self.assertEqual(o['quantity'],157); self.assertEqual(b.quantity,0)
    def test_limit_up_down_and_board_rates(self):
        for code,rate in [('600123',.1),('300123',.2),('688123',.2),('830123',.3),('920123',.3)]:
            with self.subTest(code=code):
                b=Broker(params(codes=[code])); px=10*(1+rate)
                locked=dict(date='2024-01-02',open=px,close=px,high=px,low=px,volume=100)
                o=self.order(9500); b.execute(o,locked,10)
                self.assertEqual(o['reason'],'limit_up_block')
                b.quantity=100; b.bought_date='2023-12-31'; px=10*(1-rate)
                locked.update(open=px,close=px,high=px,low=px)
                o=self.order(0); b.execute(o,locked,10)
                self.assertEqual(o['reason'],'limit_down_block')
    def test_invalid_and_same_day_orders(self):
        b=Broker(params()); o=self.order(9500,day='2024-01-02')
        b.execute(o,bar('2024-01-02'),10); self.assertEqual(o['reason'],'not_next_bar')
        o=self.order(9500); bad=bar('2024-01-02'); bad['volume']=0
        b.execute(o,bad,10); self.assertEqual(o['status'],'rejected')

class ValidationAndMetricsTests(unittest.TestCase):
    def test_params_reject_unsafe_unknown_nonfinite_multiasset(self):
        invalid=[dict(codes=['600123','600124']),dict(codes=['510300']),dict(codes=['../600123']),
                 dict(benchmark='../000300'),dict(benchmark='CN:5075'),dict(strategy='user_code'),
                 dict(fast=2.5),dict(fast=True),dict(slow=2),dict(initial_cash=float('nan')),
                 dict(max_position=1.1),dict(min_commission=-1),dict(foo=1),
                 dict(start='2024-1-02'),dict(start='2025-01-01',end='2024-01-01'),
                 dict(start='2000-01-01',end='2015-01-02')]
        for kw in invalid:
            with self.subTest(kw=kw),self.assertRaises((ValueError,TypeError)): params(**kw)
        self.assertEqual(params(start='2000-01-01',end='2015-01-01')['end'],'2015-01-01')
    def test_drawdown_initial_baseline_and_annualization(self):
        m=config.metrics([dict(equity=x) for x in (90,120,60)],[],100)
        self.assertAlmostEqual(m['max_drawdown'],.5)
        self.assertAlmostEqual(m['total_return'],-.4)
        self.assertAlmostEqual(m['annualized_return'],.6**84-1)
        self.assertAlmostEqual(config.metrics([dict(equity=80)],[],100)['max_drawdown'],.2)
        self.assertEqual(config.metrics([],[],100)['final_equity'],100)
    def test_zero_risk_free_sample_vol_oracle(self):
        m=config.metrics([dict(equity=110),dict(equity=99)],[],100)
        expected=math.sqrt(.02)*math.sqrt(252)
        self.assertAlmostEqual(m['annualized_volatility'],expected)
        self.assertAlmostEqual(m['sharpe'],0,places=12)
    def test_json_normalization(self):
        self.assertEqual(backtesting._normalize({'d':date(2024,1,1),'x':Decimal('2.5')}),{'d':'2024-01-01','x':2.5})
        self.assertIsNone(backtesting._normalize(Decimal('NaN')))
        with self.assertRaises(TypeError): backtesting._normalize(object())

class StorageSafetyTests(unittest.TestCase):
    def test_fixed_path_and_no_traversal(self):
        c=FictionalCenter()
        self.assertEqual(paths.safe_path(c,'price-fc','600123.parquet'),c.parquet/'price-fc'/'600123.parquet')
        for component in ('..','a/b','a\\b','a:b','\x00',''):
            with self.subTest(component=component),self.assertRaises(ValueError): paths.safe_path(c,component)
        c.parquet=c.dir.parent/'Elsewhere'
        with self.assertRaises(ValueError): paths.safe_path(c,'x')
    def test_reparse_point_ancestor_and_outside_path_rejected(self):
        c=FictionalCenter()
        from types import SimpleNamespace
        real=paths.os.lstat
        def lstat(p,*a,**k):
            if Path(p)==c.parquet: return SimpleNamespace(st_mode=0,st_file_attributes=1024)
            return real(p,*a,**k)
        with patch.object(paths.os,'lstat',lstat):
            with self.assertRaisesRegex(ValueError,'Reparse'): paths.safe_path(c,'price-fc','600123.parquet')
        with self.assertRaises(ValueError): paths.checked(c.dir.parent/'outside',c.dir)
    def test_metadata_sqlite_mode_readonly_and_close(self):
        c=FictionalCenter(); conn=sqlite3.connect(':memory:')
        conn.executescript('CREATE TABLE companies(code,name); CREATE TABLE index_directory(code,name); CREATE TABLE inventory(kind,code,lo,hi,n);')
        conn.execute("INSERT INTO companies VALUES('600123','Fictional')")
        def connect(db_uri,**kwargs):
            self.assertTrue(db_uri.endswith('index.sqlite3?mode=ro')); self.assertEqual(kwargs,{'uri':True})
            self.assertGreater(c.disk.depth,0); return conn
        with patch.object(Path,'exists',lambda p:True),patch.object(paths.sqlite3,'connect',connect):
            comp,idx,inv=paths.metadata(c)
        self.assertEqual(comp,{'600123':'Fictional'})
        with self.assertRaises(sqlite3.ProgrammingError): conn.execute('select 1')
    def test_missing_metadata_returns_empty(self):
        c=FictionalCenter()
        with patch.object(Path,'exists',lambda p:False): self.assertEqual(paths.metadata(c),({},{},[]))

if __name__=='__main__': unittest.main(verbosity=2)
