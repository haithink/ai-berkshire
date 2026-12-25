# 本地日线事件回测后端 v2

核心实现来自官方 DeepSeek 委派候选，经本地独立审阅、修正与单元测试。v2新增可编程Python策略与最多20只预选A股组合；initialize/handle_data、历史行情、模拟订单、持仓、日志和record接口由script_runtime.py、script_api.py、script_engine.py提供。网页编辑器和local_backtest.run_file客户端统一提交到本地服务，策略只在独立限时worker执行。可信代码拥有当前用户权限，不是安全沙箱。支持pandas/NumPy；仅日线，非完整聚宽兼容实现。完整中文文档见D:/InvestmentData/Reports/Python策略回测API使用说明.md。

以下run_backtest门面保留v1的三个预设策略；自编策略应使用local_backtest.run_file或网页“自编Python策略”，不要在服务进程直接执行用户源码。

## 公共接口

```python
import backtesting

assets = backtesting.list_assets(center=center)  # -> list[dict]
result = backtesting.run_backtest({
    "codes": ["600123"],  # 虚构示例；必须是本地 companies 中有数据的 A 股
    "start": "2021-01-01", "end": "2026-12-23",
    "strategy": "ma_cross", "initial_cash": 100000,
    "commission_bps": 3, "min_commission": 5,
    "stamp_tax_bps": 5, "slippage_bps": 5,
    "fast": 20, "slow": 60, "lookback": 20, "atr_multiple": 2.5,
    "benchmark": "000300", "max_position": 0.95,
}, center=center)
```

`center` 可省略，届时惰性导入 `data_center.center`。本包不创建数据库、不调用 `center.db()`，只使用 `center.dir`、`center.parquet`、`center.disk`（可重入锁）、`center.sql()`。外部中心应满足相同协议。Web/HTTP/任务调度、结果持久化由调用方负责；本函数为同步函数，适合放入已有后台任务。

参数 `codes/start/end` 必填。其余默认值同上，但 `strategy="buy_hold"`，`benchmark=None`。只接受已登记字段；多代码、ETF、仅指数、未知公司、无前复权或原始文件时抛 `ValueError`。错误输入也可能抛 `TypeError`；底层损坏的股票 Parquet/SQLite 错误向调用方传播。错误不会伪装成成功的空回测。基准缺失或损坏只警告并继续。

日期必须为 `YYYY-MM-DD`，最早 1990 年，一次最多 15 个日历年；请求区间最多 5000 根有效股票日线。预热额外读取前 400 个日历日，单文件扫描结果限制 5400 行（第 5401 行触发拒绝）。窗口参数为 2–250 的整数，`fast < slow`。`max_position` 在 0–1；费用均按 bps 输入，1 bps = 0.0001，最低佣金输入模拟元。数据不足时策略等待，结果附预热不足警告。

## 真实返回结构与单位

返回值可直接 `json.dumps(result, allow_nan=False)`，日期转 ISO 字符串，Decimal 转数值，非有限结果转 `null`。

```text
{
  summary: {
    initial_cash, final_cash, final_quantity, final_equity, trading_days,
    total_return, annualized_return, max_drawdown,
    annualized_volatility, sharpe, trade_count,
    total_cost, commission, stamp_tax, slippage_cost,
    risk_free_rate: 0, annualization_days: 252,
    units: {
      total_return: "fraction", annualized_return: "fraction",
      max_drawdown: "fraction", annualized_volatility: "fraction",
      sharpe: "ratio", money: "CNY_research_adjusted",
      quantity: "simulated_shares", trade_count: "filled_orders"
    }
  },
  equity: [{date, equity, cash, position_value, benchmark}],
  trades: [{order_id, signal_date, date, code, side, price, quantity,
            notional, commission, stamp_tax, slippage_cost, cash_after}],
  orders: [{id, signal_date, target_value, code, status, ...}],
  warnings: [string],
  data: {
    code, name, source: "local_parquet", price_mode: "forward_adjusted",
    first_date, last_date, requested_start, requested_end, warmup_bars,
    invalid_bars, raw_date_match, benchmark_code, benchmark_source
  },
  strategy: {
    id, parameters, signal_timing: "close",
    execution_timing: "next_available_bar_open",
    end_policy: "mark_to_market_no_forced_sale"
  },
  provenance: {implementer: "DeepSeek", coordinator, version, model,
               price_adjustment_extension}
}
```

收益率、回撤、年化波动均为**小数**：`0.12` 表示 12%。最大回撤返回非负值；Sharpe 无量纲，无风险利率取 0。现金、权益、成本、成交额、价格为前复权研究口径的模拟人民币金额；股数为模拟股数。`benchmark` 为重基到初始资金的权益值，不是指数点位或收益率；无基准或基准开始前为 `null`。UI 可乘 100 显示百分数，JSON 保持原值。

`trade_count` 是已成交订单数量，买和卖分别计数，并非完整往返次数。`annualized_return=(final_equity/initial_cash)^(252/交易日数)-1`；首日收益相对初始资金计入，波动用日收益样本标准差乘 `sqrt(252)`，Sharpe 用日均收益除以日波动再乘 `sqrt(252)`。不足两日或波动为零时相关不可定义指标为 `null`。极短区间年化不具稳定解释性。

订单 `status` 为 `pending/filled/rejected/cancelled`。成交订单附 `fill_date/quantity/side/price/reason`；执行过的订单附 `execution_date`；拒单附 `attempt_date/reason`。期末待执行订单保持 `pending`，原因 `end_of_data_no_next_bar`。典型拒单原因：`t_plus_1`、`insufficient_cash`、`limit_up_block`、`limit_down_block`、`invalid_price_or_volume`。本版每笔订单只在下一根有效 bar 尝试一次；拒单后策略可在后续收盘重新发信号。

资产列表的每项结构：

```text
{code, name, asset_type: "stock"|"index", tradable: bool,
 benchmark_only: bool, available_modes: [kind], first_date, last_date,
 source_modes: {kind: {first_date, last_date, rows}}}
```

只列有非零 inventory 记录且对应本地文件存在的标的。股票须同时有 `candlestick` 和 `price-fc` 才可交易；只有一种数据的股票仍可列出，但 `tradable=false`。日期范围为 inventory 的模式范围并集，不保证每个日期都有有效行情，实际请求仍需读取验证。

## 数据与事件规则

- 本地股票：`Parquet/price-fc/<code>.parquet` 为策略、成交、股数、整手和估值唯一价格序列。`candlestick` 只核验有效日期集合，取交集；绝不把原始价格混入模拟，也不另加原始分红。`price-bc` 不使用。
- Parquet 通过固定的参数化 `read_parquet(?)` 读取 `day/body/pos`；日期、body 日期、可选 `stockCode/indexCode` 与文件名一致性、OHLC、成交量均校验。不合格 bar 丢弃并警告，重复日期拒绝。无可用请求日线时拒绝。
- SQLite `index.sqlite3` 以 `mode=ro` 打开，只读 `companies/index_directory/inventory`。每次目录、文件及 DuckDB 读取持有 `center.disk`，可与现有下载写入串行；不发起下载。符号与目录均经过校验，拒绝任意路径、SQL、symlink/junction/reparse point。
- 股票身份来自 `companies` 与股票数据目录。指数来自独立 `index_directory`，即使股票和指数代码相同也隔离命名空间。基准容许 5–12 位安全大写字母数字串并须命中本地指数目录，覆盖六位、七位、H 前缀、CN5075/CN5082。指数只可作基准，ETF 不会被假定可用。
- 基准优先 `Parquet/index/total-return/<code>.parquet`；缺失、损坏或请求区间为空则回退 `index/price` 并提示未含分红。仍缺失则全程 `null` 并警告。以首个股票权益日期当日或之后的首根可用基准收盘重基；开始前不向后填未来数据。后续缺日仅向前延用并警告。
- 预热只提供已完成历史，不产生订单或权益。请求区间每根 bar 先在开盘尝试前次收盘订单，再按收盘计权益，最后产生当日收盘信号；最后一日不虚构下一日成交，期末按市值记账，不强平。
- 股票买入按 100 股整手；清仓卖出允许剩余零股。不做空、不融资；执行时按现金和 `max_position` 上限缩量，计费后现金不得负。当前薄接口的同日加仓会保守锁住整笔仓位的同日卖出，内置策略每天最多一单。
- 买入成交价为开盘价乘 `(1+slippage_bps/10000)`，卖出乘 `(1-slippage_bps/10000)`；滑点是合成成本，成交价可能落在日内 OHLC 之外。佣金逐笔取最低费与成交额费率的较大者，卖出额外收印花税。`total_cost` 为佣金、印花税和滑点成本之和；现金已通过成交价承担滑点，不重复扣减。
- 一字板按前收估算：普通板 10%，300/301/688/689 为 20%，4/8/920 为 30%，接近上限拒买、接近下限拒卖。不适配全部 ST、IPO 无涨跌幅期或历史制度。日线一字板判定使用整日范围，是保守的日线可成交近似，不能视为开盘盘口重演。

## 内置策略与薄 API 示例

`buy_hold`：空仓时请求最多 `cash*max_position`，成交后持有；被拒后可重试。

`ma_cross`：有 `slow` 根已完成日线后，快均线高于慢均线且空仓则入场，快均线不高于慢均线且持仓则清仓。属于均线状态规则，不要求跨越恰好发生在当天。

`breakout`：当日收盘突破此前 `lookback` 根最高价入场；持仓后按收盘高点减 `atr_multiple*ATR` 或跌破此前窗口最低价退出。ATR 仅使用已完成日线的真实波幅，退出也是收盘信号后下根开盘执行。

```python
# 仅说明本地薄 API，Web 不接受上传或执行这类 Python 程序。
from backtesting.config import validate
from backtesting.strategies import (
    Context, initialize, handle_data, history, order_target_value,
)

context = Context(validate({
    "codes": ["600123"], "start": "2024-01-02", "end": "2024-01-05",
    "strategy": "buy_hold",
}))
initialize(context)
completed = {"date": "2024-01-02", "open": 10., "close": 10.2,
             "high": 10.3, "low": 9.9, "volume": 100000., "amount": 0.}
handle_data(context, completed)  # 只追加这根已完成 bar，再运行登记策略
closes = history(context, 20, "close")
order_target_value(context, context.cash * 0.5)  # 只设 _target，绝不即时成交
# 引擎在下一根可用 bar 开盘才将该目标交给 Broker。
```

这是教学式薄接口，未实现聚宽的完整订单、组合、交易日历和回调协议。公共网页入口只有 `run_backtest` 的登记策略枚举，不提供 `exec/eval` 或自定义可执行代码入口。

## 明确局限与验证

所有结果都携带：**“前复权价格下的研究性成交与整手模拟，不是逐笔真实账户重建，未精确重演历史分红送转、税制与ST状态”**。复权锚点变更会改变历史名义价格、模拟股数和费用。不能称为精确可交易收益；未来公司行动账本适配接口仅作 provenance 扩展声明，尚未实现。

资产清单仅使用当前 `companies` 在市名单，**尚不支持退市股回测**，存在幸存者偏差，不能用于全市场历史选股的无偏结论。未模拟逐笔盘口、成交量参与上限、部分成交、冲击成本、交易所费用完整清单、历史印花税变化和利息。停牌无 bar 不成交；无完整交易日历，边界覆盖警告可能仅由周末/假期造成，缺日不自动判断为下载缺口。

独立测试位于工作区 `work/test_backtesting_core.py`：40 项通过，包括未来数据改动、下一日开盘、整手/T+1/零股卖出、独立费用与现金核算、无交易、末日订单、回撤/波动、缺失数据、基准回退及命名空间、身份校验与只读路径。使用虚构内存文件映射和 SQLite 测试替身，不写真实数据。包语法与导入已验证；真实中心端到端 Parquet 冒烟由服务整合方执行，本次未执行、未启动下载或重启服务。

整合方随后已回报真实中心只读冒烟成功：603556，2021-01-01 至 2026-12-23，ma_cross，基准 000300，1445 个交易日、24 笔成交；现金非负、signal_date < fill_date、JSON 无 NaN，基准命中 index/price。此项由整合方执行，本包协调者未重复运行。

从工作区运行：`$env:PYTHONDONTWRITEBYTECODE='1'; python work/test_backtesting_core.py`。
