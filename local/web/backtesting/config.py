"""DeepSeek generated validation/metrics; locally reviewed and corrected."""
import math
from datetime import date

_ALLOWED_KEYS = {'codes','start','end','strategy','initial_cash','commission_bps',
                 'min_commission','stamp_tax_bps','slippage_bps','fast','slow',
                 'lookback','atr_multiple','benchmark','max_position'}
_STOCK_PREFIXES = ('600','601','603','605','000','001','002','003','300','301',
                   '688','689','4','8','920')

def _is_number(x):
    return isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x)

def _valid_stock(s):
    return (isinstance(s,str) and len(s)==6 and s.isascii() and s.isdigit()
            and s.startswith(_STOCK_PREFIXES))

def _valid_iso(s):
    if not isinstance(s,str) or len(s)!=10 or not s.isascii(): return False
    try: return date.fromisoformat(s).isoformat()==s
    except ValueError: return False

def _valid_benchmark(b):
    return (isinstance(b,str) and b.isascii() and 5<=len(b)<=12
            and b.isalnum() and b==b.upper())

def validate(params):
    if not isinstance(params,dict): raise TypeError('params must be a dict')
    unknown=set(params)-_ALLOWED_KEYS
    if unknown: raise ValueError('unknown keys: '+', '.join(map(str,unknown)))
    out=dict(strategy='buy_hold',initial_cash=100000.,commission_bps=3.,
             min_commission=5.,stamp_tax_bps=5.,slippage_bps=5.,fast=20,slow=60,
             lookback=20,atr_multiple=2.5,benchmark=None,max_position=.95)
    out.update({k:v for k,v in params.items() if k in out})
    codes=params.get('codes')
    if not isinstance(codes,list) or len(codes)!=1 or not _valid_stock(codes[0]):
        raise ValueError('codes must contain exactly one valid A-share stock code')
    out['codes']=[codes[0]]
    start,end=params.get('start'),params.get('end')
    if not _valid_iso(start) or not _valid_iso(end):
        raise ValueError('start and end must be ISO YYYY-MM-DD strings')
    sd,ed=date.fromisoformat(start),date.fromisoformat(end)
    if ed<sd or sd.year<1990: raise ValueError('invalid date range')
    try: limit=sd.replace(year=sd.year+15)
    except ValueError: limit=sd.replace(year=sd.year+15,day=28)
    if ed>limit: raise ValueError('range must be <=15 calendar years')
    out['start'],out['end']=start,end
    if out['strategy'] not in ('buy_hold','ma_cross','breakout'):
        raise ValueError('invalid strategy')
    ranges={'initial_cash':(100,1e12),'commission_bps':(0,1000),
            'min_commission':(0,10000),'stamp_tax_bps':(0,1000),
            'slippage_bps':(0,1000),'max_position':(0,1),'atr_multiple':(.1,20)}
    for key,(lo,hi) in ranges.items():
        v=out[key]
        if not _is_number(v) or not lo<=v<=hi: raise ValueError(key+' out of range')
        out[key]=float(v)
    for key in ('fast','slow','lookback'):
        v=out[key]
        if type(v) is not int or not 2<=v<=250: raise ValueError(key+' must be integer in [2,250]')
    if out['fast']>=out['slow']: raise ValueError('fast must be < slow')
    if out['benchmark'] is not None and not _valid_benchmark(out['benchmark']):
        raise ValueError('invalid benchmark')
    return out

def metrics(equity,trades,initial_cash):
    eq=[float(b['equity']) for b in equity]
    final_equity=eq[-1] if eq else initial_cash
    total_return=final_equity/initial_cash-1.
    n=len(eq)
    annualized_return=annualized_volatility=sharpe=None
    if n:
        try: annualized_return=(final_equity/initial_cash)**(252./n)-1. if final_equity>0 else -1.
        except OverflowError: annualized_return=None
    if n>1:
        rets=[eq[0]/initial_cash-1.]+[(b-a)/a if a else 0. for a,b in zip(eq,eq[1:])]
        mean=sum(rets)/n
        vol=math.sqrt(sum((r-mean)**2 for r in rets)/(n-1))
        annualized_volatility=vol*math.sqrt(252.)
        sharpe=mean/vol*math.sqrt(252.) if vol else None
    peak=initial_cash
    max_dd=0.
    for v in eq:
        peak=max(peak,v)
        max_dd=max(max_dd,(peak-v)/peak if peak else 0.)
    commission=sum(t.get('commission',0.) for t in trades)
    stamp_tax=sum(t.get('stamp_tax',0.) for t in trades)
    slippage_cost=sum(t.get('slippage_cost',0.) for t in trades)
    return dict(total_return=total_return,annualized_return=annualized_return,
                max_drawdown=max_dd,annualized_volatility=annualized_volatility,
                sharpe=sharpe,trade_count=len(trades),total_cost=commission+stamp_tax+slippage_cost,
                commission=commission,stamp_tax=stamp_tax,slippage_cost=slippage_cost,
                final_equity=final_equity)
