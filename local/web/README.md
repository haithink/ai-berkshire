# AI Berkshire 本地投研工作台

Windows / Python 3.12 的本地网页应用，默认监听 http://127.0.0.1:18761/ 。包括持仓诊断、研报与技能管理、DeepSeek或兼容接口配置、全市场研究、理杏仁下载中心、Python策略回测、买入候选、前瞻模拟仓，以及移动盘Restic增量备份。

仓库仅包含源代码和虚构数据测试。数据库、持仓、个人研报、下载行情、账户配置、Windows磁盘身份、API密钥、备份密码、依赖安装目录和可执行文件留在本机。代码中的凭据字段名和示例占位符用于配置界面，不含有效凭据。

## 安装

在项目根目录使用官方Python 3.12和PowerShell。已安装的vendor、data_vendor、backtest_vendor目录不提交，重新安装依赖即可。

    py -3.12 -m pip install --target local/web/data_vendor -r local/web/requirements-data.txt
    py -3.12 -m pip install --target local/web/backtest_vendor -r local/web/backtest-requirements.txt
    py -3.12 -m pip install --target local/web/vendor -r local/web/requirements-pdf.txt
    python scripts/sync-codex-skills.py --check

数据库和大型数据默认使用D:/InvestmentData，备份默认F:/InvestmentDataBackup。当前实现的路径尚未全部集中配置。新电脑应先准备对应目录，运行以下脚本把自己的磁盘身份存入当前Windows用户的AppData。脚本不会读取或写入API密钥。

    powershell -File local/web/configure_storage.ps1 -DataDrive D -BackupDrive F
    py -3.12 -I -B -X utf8 -S local/web/server.py

首次使用移动盘还需要在D:/InvestmentData/.backup-target和F:/InvestmentDataBackup/.backup-target保存同一个新生成的UUID，作为移动盘配对标记。请勿使用别人的磁盘身份文件。凭据在网页的“密钥与计费”和“本地数据中心”配置，数据下载与模型调用仍需各自有效授权和额度。

需要开机自动恢复服务时，运行local/web/install_service.ps1。安装器仅登记当前用户的Windows任务，Python服务监督器处理自动重启与休眠恢复。命令行也支持service_host.py的start、status、restart、stop操作。

官方DeepSeek工具配置复用当前用户的~/.codex/skills/deepseek-delegate/scripts/deepseek.ps1。这个外部技能属于本机可选依赖，未包含个人技能目录。兼容OpenAI或Anthropic协议的渠道可在网页单独配置。

## 页面与数据流

- 我的持仓诊断通过127.0.0.1:8765/api/dashboard读取外部持仓服务。该服务来自独立项目，未打入本提交。缺少时显示不可用，研究和数据页面可以独立运行。
- 全市场研究使用本地SQLite、财务计算及版本化证据，再按预算运行联网四角色精简研究和候选深研。费用采用持久账本与预留控制。工作日北京时间9至12点、14至18点暂停新付费请求。
- 买入候选读取现有研究和理杏仁指数库，分别筛选个股与被动场内ETF，展示估值、数据日期和研究缺口。评分和历史估值分位未经投资业绩校准，不能作为独立交易依据。
- 模拟仓冻结建仓时名单，按后续有效交易日行情跟踪，计算收益、最大回撤和同期基准差异。使用复权收益近似处理公司行动，没有券商交易接口。
- booklab为全市场书籍规则实验，backtesting提供登记策略及受限Python策略接口，dividendlab为红利估值择时研究源码。回测需要本机授权数据，不包含原始行情或运行结果。
- Restic备份复用内容块，保留多版本快照。首次及周期性执行通读校验。备份时主数据写入等待，以保持文件和下载索引一致。Restic本体需从官方发布安装，仓库恢复密码需由各安装自行创建并妥善保存。

## 验证与限制

tests使用临时SQLite、虚构行情及模拟请求检验预算、断点、财务口径、回测、备份和模拟仓。真实行情、付费模型、生产数据目录与个人配置不属于测试输入。Restic集成测试仅在本机已有Restic和凭据时启用。

研究流程结束与研究质量验收分别记录。证据、估值容量、价格区间、引用或数值检查未通过时，报告仍会保留“部分完成”及缺口。全市场列表中的综合分数包含证据充分性影响，85分筛选尚未通过业绩校准。

项目依赖本机数据源、第三方网页结构及外部模型服务。单机关闭时定时任务不运行，恢复后再补数据。研究与回测结果均需要核对数据和假设。
