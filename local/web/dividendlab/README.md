# 红利 ETF 估值研究 · 2026-12-25
打开 research.html 即可离线查看研究结果。个人金额只在本机 personal.html 保存，未打入本包。所有数据为历史模拟，不连接交易账户。持仓快照与基金净值使用不同日期，比较窗口统一结束于 2026-12-23。

## 复现
在本机 AI Berkshire 已安装的 Python 3.12 环境，使用同级 booklab 目录，或将 BOOKLAB 环境变量指向 local/web/booklab 目录，复用其中的 common.py、data_vendor 和 backtest_vendor。依赖本机 D:/InvestmentData/Lixinger/Parquet 里相同版本的理杏仁指数库。ETF_DATA 指定本机对应的公开基金数据缓存目录。ETF_OUT 指向新的空输出目录。在 source 内运行 python study.py 然后 python build.py，依次执行主回测、整手模拟、对账与报告生成。原始行情和许可数据未打包。fetch.py 可选，用 python fetch.py 新目录 另取公开数据。网页源会变，后续派息、日期或规模快照更改时需重新核对口径，不能保证重抓可复现历史。没有 private.json 时仅生成无账户数据版本。

## 数据
cases 载明标的、指数、时段、估值窗口。signals 为过去 3/5/7/10 年的有效观测样本排名，exec 为空的是未交易的观察值。results 为资金统计，nav 是逐日资产（定投列包含新增资金），ledger 逐月资金变动。forward 为随后 12 个月含息收益，rolling 为完整月末滚动胜率，sensitivity 为敏感性测试。lots 与 lot-orders 为自然日计息、整手模拟与成交，funds 和 nav-comparison 比较基金，overlap 比较指数持仓重叠。比例均为小数。成交费和金额用人民币，funds.size 单位亿元，amt 单位万元。研究时点选择、阈值、现金收益率和交易成本均为研究假设。没有从结果中择优替代主规则。
- hold 一次买入，stage 十二个月分批，static 每月固定 75%，matched 事后平均风险仓位，tactical 三因子择时，mild 保留 75% 底仓，dyOnly / peOnly / pbOnly 分别为单因子，dca / variable 分别为等额和估值定投。
- 估值和收盘用理杏仁指数历史快照。基金费率取产品资料概要，分红及净值取天天基金，场内日线取新浪财经。四只基金以人民币比较，未拿港元全收益直接计算人民币基金跟踪误差。港股 ETF 在样本中偏贵信号集中，策略多数时间仓位较低。
- DeepSeek Flash 仅参与通用调仓和 XIRR 函数草拟，输入 163 tokens，输出 1250 tokens。回复在示例处截断，未运行原文。使用本机独立实现、手算例和资金核对验证。
