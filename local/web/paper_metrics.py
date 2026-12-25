"""Metrics for an account with no external cash flows. Reviewed DeepSeek draft."""
import math,statistics
def metrics(nav,initial):
    vals=[initial,*nav]
    if not nav or any(type(x) not in (int,float) or not math.isfinite(x) or x<=0 for x in vals):
        raise ValueError('invalid positive NAV')
    peak=initial;dd=0.;rs=[]
    for prev,v in zip(vals,vals[1:]):
        peak=max(peak,v);dd=max(dd,1-v/peak);rs.append(v/prev-1)
    n=len(nav)
    return dict(total=nav[-1]/initial-1,mdd=dd,days=n,
                annual=(nav[-1]/initial)**(252/n)-1 if n>=252 else None,
                vol=statistics.stdev(rs)*math.sqrt(252) if n>=2 else None)
