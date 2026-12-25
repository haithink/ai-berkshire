"""Local, non-financial-company pre-screen. Only emit normalized metrics."""
import io
import json
import sys
from contextlib import redirect_stdout
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from financial_rigor import exact_calc

fields = ('roe10_pct', 'fcf5_total', 'ebit', 'interest', 'gross_margin_pct',
          'cash_profit_ratio5', 'net_margin_pct', 'share_growth5_pct')
raw = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8-sig'),
                 parse_float=Decimal, parse_int=Decimal)
if not isinstance(raw, dict) or set(raw) != set(fields):
    sys.exit('Expected exactly the eight fields in demo.json.')
values = [raw[k] for k in fields]
if not all(isinstance(x, Decimal) and x.is_finite() and -15 <= x.as_tuple().exponent <= 15
           and len(x.as_tuple().digits) <= 24 for x in values):
    sys.exit('Only finite numeric values are accepted. Check units and missing data.')
roe, fcf, ebit, interest, gross, cash, net, shares = values
if interest <= 0:
    sys.exit('Interest expense must be positive. Review manually.')
with redirect_stdout(io.StringIO()):
    cover = exact_calc(f'{ebit:f}/{interest:f}')
if cover is None:
    sys.exit('Calculation failed.')
flags = [roe < 8, fcf < 0, cover < 2, gross < 15, cash < Decimal('0.7'), net < 5, shares > 20]
print(json.dumps(dict(roe=str(roe), fcf_sign='negative' if fcf < 0 else 'positive' if fcf > 0 else 'zero',
                      cover=str(cover), gross=str(gross), cash=str(cash), net=str(net), shares=str(shares),
                      hits=[i for i, hit in enumerate(flags, 1) if hit])))
