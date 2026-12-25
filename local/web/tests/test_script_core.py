"""Independent fictional tests. Run in this separate Python process, never service."""
import builtins
import copy
import json
import math
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

WEB=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(WEB/'backtest_vendor'),str(WEB)]
import numpy as np
import pandas as pd
from backtesting.script_engine import simulate_script,normalize_params,prepare_series,target_quantity
from backtesting.script_api import ScriptAPI
from backtesting.script_runtime import ScriptRuntime,StrategyError

A='600123'; B='600124'
def bar(day,price=10,opening=None):
    o=float(price if opening is None else opening); c=float(price)
    return dict(date=day,open=o,close=c,high=max(o,c)+.1,low=min(o,c)-.1,volume=10000.,amount=0.)
def series(prices=(10,10,10,10),first='2024-01-02'):
    d=date.fromisoformat(first)
    return [bar(str(d+timedelta(days=i)),p) for i,p in enumerate(prices)]
def params(codes=None,**kw):
    p=dict(codes=codes or [A],start='2024-01-02',end='2024-01-05',initial_cash=100000,
           commission_bps=0,min_commission=0,stamp_tax_bps=0,slippage_bps=0,max_position=1)
    p.update(kw); return p
def run(source,data=None,p=None,bm=None,warnings=None):
    return simulate_script(p or params(),data or {A:series()},bm or [],source,warnings if warnings is not None else [])

class EngineTests(unittest.TestCase):
    def test_multiasset_shared_cash_and_fee_cap(self):
        p=params([B,A],initial_cash=10000,max_position=.95,commission_bps=3,min_commission=5,slippage_bps=5)
        r=run("from jqdata import *\ndef handle_data(c,d):\n if c.current_dt.day==2:\n  for s in c.params['codes']: order_target_value(s,9500)\n",{A:series(),B:series()},p)
        self.assertLessEqual(r['equity'][1]['position_value']/r['equity'][1]['equity'],.95+1e-12)
        self.assertTrue(all(x['cash']>=0 for x in r['equity']))
        self.assertEqual(r['trades'][0]['code'],B)
        self.assertEqual(r['orders'][0]['code'],B)
        self.assertTrue(any(o.get('reason')=='max_position_limit' for o in r['orders']))
        self.assertAlmostEqual(r['summary']['final_cash'],10000-sum(t['notional']+t['commission'] for t in r['trades']))

    def test_two_assets_fill_from_one_bank(self):
        src="from jqdata import *\ndef handle_data(c,d):\n if c.current_dt.day==2:\n  order_target_value('600123',4000)\n  order_target_value('600124',4000)\n"
        r=run(src,{A:series(),B:series()},params([A,B],initial_cash=10000))
        self.assertEqual(len(r['trades']),2); self.assertEqual(r['summary']['final_cash'],2000)
        self.assertEqual(r['positions'][A]['total_amount'],400)
        self.assertEqual(r['positions'][B]['total_amount'],400)
        self.assertEqual(r['summary']['final_equity'],10000)

    def test_global_fifo_sell_then_buy_rotation_funds_purchase(self):
        src="""from jqdata import *
def handle_data(c,d):
 if c.current_dt.day==2:
  order_target_value('600123',4000)
  order_target_value('600124',4000)
 if c.current_dt.day==3:
  order_target('600124',0)
  order('600123',600)
"""
        r=run(src,{A:series(),B:series()},params([A,B],initial_cash=10000))
        self.assertEqual([(t['code'],t['side'],t['quantity']) for t in r['trades'][-2:]],
                         [(B,'sell',400),(A,'buy',600)])
        self.assertEqual(r['positions'][A]['total_amount'],1000)
        self.assertNotIn(B,r['positions'])
        self.assertEqual(r['summary']['final_cash'],0)

    def test_global_cap_with_fees_numerical_grid(self):
        src="from jqdata import *\ndef handle_data(c,d):\n if c.current_dt.day==2:\n  for s in c.params['codes']: order_target_value(s,1e9)\n"
        for maxp in (0,.1,.5,.95,1):
            for fee in (0,5,100):
                with self.subTest(maxp=maxp,fee=fee):
                    p=params([A,B],initial_cash=10000,max_position=maxp,min_commission=fee,commission_bps=30,slippage_bps=50)
                    r=run(src,{A:series(),B:series()},p)
                    row=r['equity'][1]
                    self.assertLessEqual(row['position_value'],maxp*row['equity']+1e-8)
                    self.assertGreaterEqual(row['cash'],0)

    def test_target_quantity_uses_open_not_signal_close(self):
        src="from jqdata import *\ndef handle_data(c,d):\n if c.current_dt.day==2: order_target('600123',300)\n"
        bs=series(); bs[1]=bar('2024-01-03',20,opening=20)
        r=run(src,{A:bs})
        self.assertEqual(r['trades'][0]['quantity'],300)
        self.assertEqual(r['trades'][0]['price'],20)
        self.assertEqual(r['trades'][0]['notional'],6000)

    def test_four_order_types_and_signed_deltas(self):
        src="""from jqdata import *
def handle_data(c,d):
 day=c.current_dt.day
 if day==2: order('600123',300)
 if day==3: order_value('600123',-1000)
 if day==4: order_target('600123',100)
 if day==5: order_target_value('600123',0)
"""
        r=run(src,{A:series((10,10,10,10,10))},params(end='2024-01-06'))
        self.assertEqual([(t['side'],t['quantity']) for t in r['trades']],[('buy',300),('sell',100),('sell',100),('sell',100)])
        self.assertEqual(r['positions'],{})
        self.assertTrue(all(t['signal_date']<t['date'] for t in r['trades']))

    def test_suspension_pending_waits_and_marks_carry_forward(self):
        src="""from jqdata import *
def handle_data(c,d):
 if c.current_dt.day==2: order('600124',100)
 if c.current_dt.day==3: order_target('600124',0)
 record(paused=int(d['600124'].paused), value=c.portfolio.total_value)
"""
        data={A:series((10,10,10,10,10)),B:[bar('2024-01-02',20),bar('2024-01-03',20),bar('2024-01-06',30)]}
        r=run(src,data,params([A,B],end='2024-01-06'))
        self.assertEqual([t['date'] for t in r['trades']],['2024-01-03','2024-01-06'])
        self.assertEqual(r['records'][2]['paused'],1)
        self.assertEqual(r['equity'][2]['equity'],100000)
        self.assertEqual(r['equity'][3]['equity'],100000)
        self.assertEqual(r['equity'][4]['equity'],101000)

    def test_no_backward_price_fill_before_first_bar(self):
        src="""from jqdata import *
def handle_data(c,d):
 if c.current_dt.day<4:
  assert d['600124'].paused and d['600124'].last_price is None
  assert history(3,security_list=['600124'],df=False)['600124']==[]
 if c.current_dt.day==2: order('600124',100)
"""
        r=run(src,{A:series(),B:[bar('2024-01-04',20),bar('2024-01-05',20)]},params([A,B]))
        self.assertEqual(r['trades'][0]['date'],'2024-01-04')
        self.assertEqual(r['equity'][0]['position_value'],0)

    def test_t_plus_one_same_open_sell_is_rejected(self):
        src="from jqdata import *\ndef handle_data(c,d):\n if c.current_dt.day==2:\n  order('600123',300)\n  order('600123',-100)\n if c.current_dt.day==3: order_target('600123',0)\n"
        r=run(src)
        self.assertEqual(r['orders'][1]['reason'],'t_plus_1')
        self.assertEqual([(t['side'],t['quantity']) for t in r['trades']],[('buy',300),('sell',300)])

    def test_independent_cost_and_average_cost_oracle(self):
        src="from jqdata import *\ndef handle_data(c,d):\n if c.current_dt.day==2: order('600123',300)\n if c.current_dt.day==3:\n  record(avg=c.portfolio.positions['600123'].avg_cost, closeable=c.portfolio.positions['600123'].closeable_amount)\n  order('600123',-100)\n"
        p=params(initial_cash=10000,commission_bps=3,min_commission=5,stamp_tax_bps=5,slippage_bps=5)
        r=run(src,p=p)
        buy=300*10.005; sell=100*9.995
        expected=10000-buy-5+sell-5-sell*.0005
        self.assertAlmostEqual(r['summary']['final_cash'],expected)
        self.assertAlmostEqual(r['records'][0]['avg'],(buy+5)/300)
        self.assertEqual(r['records'][0]['closeable'],0)
        self.assertAlmostEqual(r['positions'][A]['avg_cost'],(buy+5)/300)
        self.assertAlmostEqual(r['summary']['total_cost'],10+sell*.0005+2)

    def test_order_cannot_spend_negative_cash(self):
        src="from jqdata import *\ndef handle_data(c,d):\n if c.current_dt.day==2:\n  order('600123',1000000)\n  order('600124',1000000)\n"
        r=run(src,{A:series(),B:series()},params([A,B],initial_cash=10000,min_commission=999,slippage_bps=999,commission_bps=999))
        self.assertGreaterEqual(r['summary']['final_cash'],0)
        self.assertTrue(all(t['cash_after']>=0 for t in r['trades']))

    def test_final_signals_do_not_fill_or_force_liquidation(self):
        src="from jqdata import *\ndef handle_data(c,d):\n if c.current_dt.day in (2,5): order('600123',100)\n"
        r=run(src)
        self.assertEqual(len(r['trades']),1)
        self.assertEqual(r['positions'][A]['total_amount'],100)
        self.assertEqual(r['orders'][-1]['status'],'pending')
        self.assertEqual(r['orders'][-1]['reason'],'end_of_data_no_next_bar')

    def test_no_trade_and_metrics_initial_cash_baseline(self):
        r=run('def handle_data(c,d): pass')
        self.assertEqual(r['summary']['total_return'],0)
        self.assertEqual(r['summary']['final_equity'],100000)
        self.assertEqual(r['positions'],{})
        self.assertIsNone(r['summary']['sharpe'])

    def test_future_mutation_preserves_prior_results(self):
        src="from jqdata import *\ndef handle_data(c,d):\n for s in c.params['codes']:\n  x=history(2,security_list=[s],df=False)[s]\n  if len(x)>1 and x[-1]>x[-2]: order_target_value(s,10000)\n record(price=d['600123'].close)\n"
        data={A:series((10,11,12,13)),B:series((10,9,10,11))}
        changed=copy.deepcopy(data); changed[A][-1]=bar('2024-01-05',999,opening=13)
        r1=run(src,data,params([A,B])); r2=run(src,changed,params([A,B]))
        self.assertEqual(r1['equity'][:-1],r2['equity'][:-1])
        self.assertEqual(r1['trades'],r2['trades'])
        self.assertEqual(r1['records'][:-1],r2['records'][:-1])

    def test_initialization_empty_then_warmup_at_first_close(self):
        src="""from jqdata import *
def initialize(c):
 assert c.current_dt is None
 assert c.params['initial_cash']==100000
 assert history(20,df=False)['600123']==[]
 assert get_current_data()['600123'].last_price is None
def handle_data(c,d):
 if c.current_dt.day==2: record(n=len(history(20,df=False)['600123']), close=d['600123'].close)
"""
        r=run(src,{A:series((7,8,9,10,11),first='2023-12-30')})
        self.assertEqual(r['records'][0],dict(date='2024-01-02',n=4.,close=10.))

    def test_benchmark_rebased_late_no_future_fill(self):
        bm=[dict(date='2023-12-31',close=1),dict(date='2024-01-03',close=100),dict(date='2024-01-05',close=110)]
        r=run('',p=params(benchmark='CN5075'),bm=bm)
        self.assertEqual([e['benchmark'] for e in r['equity']],[None,100000,100000,110000])
        self.assertTrue(any('close' in w for w in r['warnings']))

    def test_schema_positions_all_plain_json_and_inputs_unchanged(self):
        source="from jqdata import *\ndef handle_data(c,d):\n if c.current_dt.day==2: order('600123',100)\n record(x=1)\n log.info('day',c.current_dt.day)\n"
        p=params(); data={A:series()}; original=copy.deepcopy((p,data))
        r=run(source,data,p)
        self.assertTrue(set(('summary','equity','trades','orders','logs','records','positions')).issubset(r))
        self.assertIsInstance(r['positions'][A],dict)
        json.dumps(r,allow_nan=False)
        self.assertEqual((p,data),original)

    def test_limit_up_rejected(self):
        bs=series(); bs[1]=dict(date='2024-01-03',open=11,close=11,high=11,low=11,volume=10000)
        r=run("from jqdata import *\ndef handle_data(c,d):\n if c.current_dt.day==2: order('600123',100)\n",{A:bs})
        self.assertEqual(r['orders'][0]['reason'],'limit_up_block')

class APITests(unittest.TestCase):
    def setUp(self):
        self.api=ScriptAPI(normalize_params(params([A,B])))
        self.api.day='2024-01-04'
        self.api.visible[A]=series((10,11,12),first='2024-01-02')
        self.api.visible[B]=[bar('2024-01-02',20),bar('2024-01-04',22)]
        self.api.today={A:self.api.visible[A][-1],B:self.api.visible[B][-1]}
    def test_history_dataframe_dates_alignment_no_backward_fill(self):
        df=self.api.history(2)
        self.assertIsInstance(df.index,pd.DatetimeIndex)
        self.assertEqual(df.loc['2024-01-04',A],12)
        self.assertTrue(pd.isna(df.loc['2024-01-03',B]))
        df.iloc[-1,0]=999
        self.assertEqual(self.api.visible[A][-1]['close'],12)
    def test_history_dict_and_attribute_history(self):
        self.assertEqual(self.api.history(2,security_list=A+'.XSHG',df=False),{A:[11,12]})
        self.assertEqual(self.api.attribute_history(B,2,fields=['open','close'],df=False),{'open':[20,22],'close':[20,22]})
        self.assertIsInstance(self.api.attribute_history(A,2).index,pd.DatetimeIndex)
    def test_get_price_date_limits_fields_and_count(self):
        df=self.api.get_price(A,end_date='2024-01-03',count=1,fields=['close'])
        self.assertEqual(list(df['close']),[11])
        self.assertIsInstance(df.index,pd.DatetimeIndex)
        self.assertEqual(len(self.api.get_price(A,start_date='2024-01-03')),2)
        self.assertEqual(len(self.api.get_price(A,end_date=pd.Timestamp('2024-01-04 15:00'))),3)
        with self.assertRaisesRegex(ValueError,'future'): self.api.get_price(A,end_date='2024-01-05')
    def test_api_unsupported_modes_explicitly_fail(self):
        calls=[lambda:self.api.history(2,unit='1m'),lambda:self.api.attribute_history(A,2,skip_paused=False),
               lambda:self.api.get_price(A,frequency='minute'),lambda:self.api.get_price(A,fields='secret'),
               lambda:self.api.run_daily(lambda c:None,time='open'),lambda:self.api.set_benchmark('000300'),
               lambda:self.api.get_price(A,start_date='2024-01-02',count=2)]
        for f in calls:
            with self.subTest(f=f),self.assertRaises((ValueError,NotImplementedError)): f()
    def test_normalize_and_preselection(self):
        self.assertEqual(self.api.normalize(A+'.XSHE'),A)
        for code in ('../600123','CN5075','600125','６００１２３'):
            with self.subTest(code=code),self.assertRaises(ValueError): self.api.order(code,100)
    def test_current_data_paused_uses_no_old_ohlc(self):
        del self.api.today[B]
        d=self.api.get_current_data()
        self.assertTrue(d[B].paused); self.assertEqual(d[B].last_price,22)
        self.assertIsNone(d[B].close); self.assertFalse(d[A].paused)
    def test_order_receipt_detached_and_bad_amounts(self):
        o=self.api.order(A,100); o['amount']=999999
        self.assertEqual(self.api.orders[0]['amount'],100)
        for value in (True,float('nan'),float('inf'),1.5):
            with self.subTest(value=value),self.assertRaises(ValueError): self.api.order(A,value)
        self.api.record(npvalue=np.float64(2.5))
        self.assertEqual(self.api.records[self.api.day]['npvalue'],2.5)
    def test_log_record_and_order_caps(self):
        for i in range(1005): self.api.log.info(i,'x'*1100)
        self.assertEqual(len(self.api.logs),1000)
        self.assertEqual(len(self.api.logs[0]['message']),1000)
        self.api.record(**{f'x{i}':i for i in range(20)})
        self.api.record(x0=5)
        with self.assertRaises(ValueError): self.api.record(overflow=1)
        self.assertNotIn('overflow',self.api.records[self.api.day])
        for i in range(20000): self.api.order(A,100)
        with self.assertRaises(ValueError): self.api.order(A,100)
    def test_record_fields_dates_schedule_and_nonnumeric_caps(self):
        for kwargs in (dict(date=1),dict(bad=float('nan')),dict(bad='text')):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError): self.api.record(**kwargs)
        self.api.records={str(date(2000,1,1)+timedelta(days=i)):{'x':1} for i in range(5000)}
        self.api.day='2020-01-01'
        with self.assertRaises(ValueError): self.api.record(x=1)
        for i in range(50): self.api.run_daily(lambda c:None)
        with self.assertRaises(ValueError): self.api.run_daily(lambda c:None)
    def test_initialization_no_orders_or_future_prices(self):
        api=ScriptAPI(normalize_params(params()))
        self.assertEqual(api.history(2,df=False),{A:[]})
        self.assertTrue(api.get_price(A).empty)
        with self.assertRaises(ValueError): api.get_price(A,end_date='2024-01-02')
        with self.assertRaises(ValueError): api.order(A,100)
        with self.assertRaises(ValueError): api.record(x=1)
    def test_benchmark_only_configured_allowed(self):
        self.api.p['benchmark']='CN5075'
        self.api.set_benchmark('CN5075')
        with self.assertRaises(NotImplementedError): self.api.set_benchmark('CN5082')
    def test_delta_lot_rounding(self):
        self.assertEqual(target_quantity(dict(kind='quantity',amount=-157),300,10),200)
        self.assertEqual(target_quantity(dict(kind='value',amount=-1500),300,10),200)
        self.assertEqual(target_quantity(dict(kind='quantity',amount=-999),300,10),0)
        self.assertEqual(target_quantity(dict(kind='target_quantity',amount=157),0,10),100)

class RuntimeTests(unittest.TestCase):
    def test_callbacks_order_free_python_and_imports(self):
        source="""from jqdata import *
import math
import numpy as np
import pandas as pd
def helper(): return sum(i*i for i in range(3))
def initialize(c):
 g.n=helper()
 run_daily(scheduled,time='close')
def scheduled(c):
 g.n+=10
 log.info('scheduled',g.n)
def handle_data(c,data):
 g.n+=1
 log.info('handle',g.n)
 record(n=np.float64(g.n),df=float(history(1).iloc[-1,0]))
def after_trading_end(c): log.info('after',g.n)
"""
        r=run(source)
        self.assertEqual([x['message'].split()[0] for x in r['logs'][:3]],['handle','scheduled','after'])
        self.assertEqual(r['records'][0]['n'],6)
        self.assertEqual(r['records'][1]['n'],17)
    def test_fresh_g_and_no_global_import_changes(self):
        before=builtins.__import__; prev=sys.modules.get('jqdata')
        src="import jqdata as jq\nfrom jqdata import *\ndef initialize(c):\n assert not hasattr(g,'old')\n g.old=1\n log.info('new')\n"
        r1=run(src);r2=run(src)
        self.assertEqual(r1['logs'],r2['logs'])
        self.assertIs(builtins.__import__,before); self.assertIs(sys.modules.get('jqdata'),prev)
    def test_errors_have_line_number_without_source_dump(self):
        source="from jqdata import *\ndef helper():\n raise ValueError('broken')\ndef handle_data(c,d):\n helper()\n"
        with self.assertRaises(StrategyError) as cm: run(source)
        self.assertEqual(cm.exception.line,3)
        self.assertIn('<strategy>:3',str(cm.exception)); self.assertNotIn(source,str(cm.exception))
        self.assertEqual(cm.exception.phase,'handle_data')
    def test_syntax_error_source_limit_and_unsupported_before(self):
        with self.assertRaises(StrategyError) as cm: run('def bad(:\n pass')
        self.assertEqual(cm.exception.line,1)
        with self.assertRaises(StrategyError): run('#'*64001)
        with self.assertRaisesRegex(StrategyError,'before_trading_start'): run('def before_trading_start(c): pass')
    def test_initialization_order_error_line_and_noncallable_callback(self):
        with self.assertRaises(StrategyError) as cm: run("from jqdata import *\ndef initialize(c):\n order('600123',100)\n")
        self.assertEqual(cm.exception.line,3)
        with self.assertRaisesRegex(StrategyError,'not callable'): run('handle_data=42')

    def test_user_future_price_request_fails_at_strategy_line(self):
        src="from jqdata import *\ndef handle_data(c,d):\n get_price('600123',end_date='2025-01-01')\n"
        with self.assertRaises(StrategyError) as cm: run(src)
        self.assertEqual(cm.exception.line,3)
        self.assertIn('future',str(cm.exception))

    def test_64000_source_boundary(self):
        r=run('#'*64000)
        self.assertEqual(r['trades'],[])

    def test_scheduled_error_line(self):
        src="from jqdata import *\ndef initialize(c): run_daily(bad)\ndef bad(c):\n raise RuntimeError('scheduled failure')\n"
        with self.assertRaises(StrategyError) as cm: run(src)
        self.assertEqual(cm.exception.line,4)
        self.assertEqual(cm.exception.phase,'close_callbacks')

class InputTests(unittest.TestCase):
    def test_code_date_and_input_limits(self):
        for p in (params([A,A]),params([A]*21),params(['510300']),params(start='2024-1-02'),params(max_position=1.1)):
            with self.subTest(p=p),self.assertRaises(ValueError): normalize_params(p)
        p=normalize_params(params([A+'.XSHG',B],benchmark='CN5075',metadata={'x':1}))
        self.assertEqual(p['codes'],[A,B]); self.assertEqual(p['benchmark'],'CN5075')
        self.assertEqual(p['metadata'],{'x':1})
    def test_bad_rows_duplicates_and_missing_codes_fail(self):
        fixtures=[{A:series(),B:series()},{A:[bar('2024-01-02'),bar('2024-01-02')]},{A:[]}]
        for data in fixtures:
            with self.subTest(data=data),self.assertRaises(ValueError): run('',data)
        for field,value in [('volume',0),('open',0),('close',float('nan')),('high',1)]:
            data={A:series()};data[A][0][field]=value
            with self.subTest(field=field),self.assertRaises(ValueError): run('',data)
    def test_benchmark_duplicates_and_daily_union_limits(self):
        with self.assertRaises(ValueError): run('',bm=[dict(date='2024-01-02',close=10)]*2)
        data={A:series([10]*5001,first='2010-01-01')}
        with self.assertRaises(ValueError): run('',data,params(start='2010-01-01',end='2024-01-01'))
        with self.assertRaises(ValueError): run('',{A:series([10]*5401,first='2010-01-01')})

if __name__=='__main__': unittest.main(verbosity=2)
