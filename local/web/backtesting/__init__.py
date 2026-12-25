"""Local research backtest public facade."""
from datetime import date, datetime
from decimal import Decimal
import math
from typing import Any

from .config import validate
from .catalog import list_assets
from .paths import get_center
from .loader import load
from .engine import simulate

__all__ = ["run_backtest", "list_assets"]

_BASE_WARNINGS = [
    "前复权价格下的研究性成交与整手模拟，不是逐笔真实账户重建，未精确重演历史分红送转、税制与ST状态",
    "Research-only simulation using fixed current tax and commission assumptions and estimated board limits (10/20/30%) that do not reproduce historical ST or IPO regimes.",
    "No intraday liquidity modeling is performed.",
]


def _normalize(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return _normalize(float(value))
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {str(k): _normalize(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_normalize(v) for v in value]
    if value is None or isinstance(value, (bool, int, str)):
        return value
    raise TypeError(f"Unsupported type in backtest result: {type(value).__name__}")


def run_backtest(params: dict, center=None) -> dict:
    p = validate(params)
    center_path = get_center(center)
    warnings = list(_BASE_WARNINGS)
    bars, bm, data = load(center_path, p, warnings)
    result = simulate(p, bars, bm, warnings)

    raw_warnings = list(warnings)
    raw_warnings.extend(result.get("warnings", []) if isinstance(result, dict) else [])
    deduped = list(dict.fromkeys(w for w in raw_warnings if w is not None))

    output = dict(result) if isinstance(result, dict) else {}
    output["warnings"] = deduped
    output["data"] = data
    output["strategy"] = {
        "id": p["strategy"],
        "parameters": p,
        "signal_timing": "close",
        "execution_timing": "next_available_bar_open",
        "end_policy": "mark_to_market_no_forced_sale",
    }
    output["provenance"] = {
        "implementer": "DeepSeek",
        "coordinator": "local independent review",
        "version": "1.0",
        "model": "deepseek-v4-flash (response model deepseek-flash)",
        "price_adjustment_extension": "future corporate_action_ledger adapter, not implemented",
    }
    return _normalize(output)
