"""Browser contracts for the installed SKILL.md packages. No user supplied paths."""
from pathlib import Path
from research import Issue

PACKAGES=Path(__file__).resolve().parents[2]/'codex-skills'
CAT={}

def field(key,label,example='',kind='text',required=False,options=None):
    return dict(key=key,label=label,example=example,kind=kind,required=required,options=options or [])
def pick(k,n,items):return field(k,n,items[0],'select',True,items)
def doc(k,n,example='',required=False):return field(k,n,example,'doc',required)
def scalar(k,n,v='',required=False):return field(k,n,v,'number',required)
def add(k,title,summary,goal,steps,*fields):
    CAT[k]=dict(id=k,title=title,group=group,desc=summary,goal=goal,steps=steps.split('｜'),fields=fields)

company=field('subject','公司或股票代码','贵州茅台 600519','stock',True)
batch=field('subject','公司清单','600519、000858、000568','stocks',True)
industry=field('subject','行业或主题','数据中心液冷','text',True)
region=field('region','研究范围','中国及全球主要供应商')
period=field('period','财报期间','2025 年报','text',True)
material=doc('text','研究资料或年报摘录')
focus=field('focus','重点问题','利润的现金含量是否改善？')
name=field('subject','标题或公司','业务质量研究','text',True)
body=doc('text','待处理文稿','营业总收入同比上升 8%，但经营现金流下降。需进一步核对回款周期。',True)
question=field('subject','问题','如何区分好生意和好价格？','area',True)

group='公司研究'
add('investment-research','公司深度研究','从生意、竞争壁垒到估值与反证','按四种价值投资视角交叉审查商业本质、竞争优势、资本配置与长期风险。逐项列出证据和反例，给出分情景假设。','商业模式与客户价值｜护城河及竞争证据｜管理层与资本回报｜三情景估值与反面检验',company,focus,material)
add('investment-research-lite','公司研究精简版','快速抓住核心论点和最大不确定性','按证据充足度分级，每个核心判断给一条反证，最后写简短决策备忘录。','信息分级与取数｜生意、护城河与风险｜管理层、行业与估值｜关键假设和证伪条件',company,focus,material)
add('investment-team','四角色联合研究','商业、财务、行业与风控观点会审','分开呈现商业分析、财务验算、行业研究和风险审查的依据及分歧，最后汇总共识。','商业分析｜财务分析｜行业比较｜风险质询与分歧裁决',company,field('peer','对照企业','五粮液、泸州老窖'),focus,material)
add('private-company-research','未上市公司研究','在披露有限时拆解商业模式和估值边界','区分公司披露、媒体转述和估计，验证融资轮次，反推单位经济模型与估值区间。','资料可信度｜商业模式与单位经济｜融资及可比公司｜估值区间与不可验证项',field('subject','公司名称','一家工业机器人初创企业','text',True),field('stage','发展阶段','B 轮'),field('peer','可比公司','同类上市机器人厂商'),material)
add('management-deep-dive','管理层纵深研究','把过往承诺与资本配置结果放在一起核对','建立履历与承诺兑现时间线，检查关联交易、激励机制、逆境表现和资本配置。','任职与关键决策｜承诺对照实际结果｜激励及治理冲突｜资本配置复盘',company,field('person','管理者或职务','董事长','text',True),field('period','任期或观察期','近五年'),doc('text','公开讲话及实施记录'))
add('investment-checklist','投资前六关检查','逐家公司核对能力圈、护城河和决策纪律','逐公司按六关列出通过、否决、待核查及原因，附镜子测试，资料不全不判通过。','能力圈与经济特征｜护城河与管理层｜安全边际与仓位纪律｜快速否决与镜子测试',batch,field('focus','否决条件','无法解释利润来源或持续稀释股本'),material)

group='财报与数据'
add('earnings-review','财报精读','核对当期与上期的利润、现金流和异常项目','只分析指定报告期，先核对口径，再解释收入、毛利、现金流、非经常性损益和管理层指引。','确认公告与报告期｜收入利润桥接｜现金流和资产负债表｜异常项目与下期观察',company,period,focus,material)
add('earnings-team','财报联合解读','从四种视角到一篇经过审读的财报稿','分别给出四种视角和争议，列示三项最大变化，再做编辑与读者审阅。只生成草稿，不执行发布。','当期核心变化｜四视角审读｜综合报告与反方意见｜编辑校核及读者审阅',company,period,field('reader','目标读者','有基本财务知识的投资者'),material)
add('financial-data','财务数据交叉验证','核对两组数据的差异、单位和时间口径','对同一口径的两个独立来源计算偏差，超过 1% 标记。解释差异可能来自币种、单位、期间或会计定义，列出原始来源。','锁定指标和时点｜统一币种及单位｜双源比对｜解释偏差',company,field('item','期间、指标与单位','2025 年营业收入（亿元）','text',True),field('labelA','来源 A','年度报告'),scalar('a','数值 A','100'),field('labelB','来源 B','独立数据库'),scalar('b','数值 B','101.2'))
add('quality-screen','七项质量筛选','检查十年回报、现金质量和股本变化','按七项去劣规则逐项展示数据窗口、阈值和豁免条件。不能把数据不足当达标。','十年资本回报｜五年自由现金流和偿债能力｜利润质量与股本稀释｜三类豁免复核',batch,field('focus','行业特征或豁免依据','检查是否属于高周转薄利模式'),material)
add('news-pulse','股价异动归因','对齐事件时间线，区分事实与市场猜测','分别检查公司事件、监管政策、同业和情绪。先排序证据再研判可能原因，不能因时间相近断言因果。','确定异动窗口｜四类事件排查｜对比时间与价格｜是否重审原假设',company,pick('period','观察窗口',['近 1 个交易日','近 5 个交易日','近 20 个交易日']),field('event','关注事件','业绩披露后股价波动'),doc('text','公告与新闻时间线'))

group='行业与主题'
add('industry-research','行业全景研究','绘制产业链，识别利润池和关键参与者','从需求驱动到供给约束，按上下游列示关键企业、竞争格局、利润分配及逆向证据。','需求与反例｜产业链全景｜头部企业比较｜利润池和长期风险',industry,region,doc('text','产业链线索或数据'))
add('industry-funnel','行业漏斗筛选','逐层比较候选公司，保留每轮淘汰理由','先看估值、ROE、经营现金流、负债和护城河，再做可比性审查，证据足够时最多选三家进一步研究。','界定初始池｜五项粗筛｜候选深度比较｜前三家与淘汰记录',industry,field('candidates','候选公司或代码','600519、000858、000568','stocks'),region,material)
add('bottleneck-hunter','供应链瓶颈猎手','寻找供需失衡、扩产时滞与替代风险','把趋势拆成物理需求单元，逐节点比较产能、良率、交期、扩产速度和替代路线，给出瓶颈解除条件。','趋势真实性｜物理需求拆解｜产能、良率和扩产时滞｜供应商与解除信号',industry,region,field('focus','关键环节','冷板与快速接头'),material)
add('era-alpha','时代 α 捕手','识别高增长行业的定价权和增长拐点','先绘行业认知地图，再提出核心问题，用财务与高频数据交叉验证，设定估值锚与失效信号。','行业认知地图｜核心问题与定价权｜财务及高频验证｜估值锚和拐点监测',industry,region,field('horizon','观察周期','未来三年'),material)

group='组合与跟踪'
add('income-investment','股息与收益投资','衡量分红覆盖、税前现金收入和削减风险','区分核心收益与机会收益，检验可分配现金覆盖、分红连续性和压力情景。税务信息不足时不要计算税后收益。','分红来源与持续性｜现金覆盖与杠杆｜收益率和压力测试｜组合角色与退出条件',company,pick('role','组合角色',['核心收益','机会收益','尚未确定']),pick('state','持有状态',['新研究','已有持仓']),scalar('dividend','每股年度现金分红','2.5'),scalar('price','同币种参考股价','50'),scalar('quantity','持有股数','100'),field('currency','币种','人民币'),material)
add('portfolio-review','投资组合复盘','计算权重集中度，识别相关性和风险敞口','先核对总权重，再检查集中度、现金缓冲和共同风险因子。用压力情景指出缺口，不提供个性化交易指令。','权重核对｜集中度与现金｜相关性与压力情景｜再平衡纪律',field('subject','组合名称','示例组合','text',True),field('positions','每行填写名称和百分比，合计 100%','甲公司 40%\n乙公司 35%\n现金 25%','area',True),field('focus','风险约束','单一公司权重不高于 30%'))
add('thesis-tracker','投资逻辑跟踪','建立投资假设、红线及季度检验记录','形成五句核心论点、可量化假设、红线和估值锚；季度模式逐项对照旧基线与新增证据，标注未验证项。','初始投资逻辑｜量化假设与红线｜检查事实变化｜形成可复用快照',company,pick('action','跟踪方式',['建立基线','季度检查']),doc('base','原有投资逻辑或历史研报'),doc('text','核心假设或本期新证据','经营现金流长期覆盖净利润，需用下一期年报验证。',True))
add('thesis-drift','投资逻辑漂移检测','并排核对两份报告的事实、价格和措辞变化','对同一公司两版材料逐条比较核心假设、红线、估值和证据，区分事实变化、价格变化和表述差异，缺失基线时不推断。','验证同一对象和时序｜提取核心假设及红线｜区分事实、价格与措辞｜列出可追溯差异',field('subject','公司或研究对象','示例公司','text',True),doc('base','旧版基线','毛利率维持在 30% 以上。\n经营现金流为正。',True),doc('text','新版快照','毛利率降至 26%。\n经营现金流为正。',True))

group='写作与评测'
add('dyp-ask','段永平式问答','用本分、能力圈和长期视角拆解问题','用朴素的商业逻辑回应问题，列出前提、反问和不确定性。不冒充本人，不伪造引语。','澄清问题｜能力圈与生意本质｜反问关键假设｜长期视角的回答',question,doc('text','背景和已有判断'))
add('deep-company-series','看懂一家公司','把复杂公司研究组织成 3 至 8 篇系列文章','规划指定篇数的递进系列，每篇含核心问题、关键证据、反例与衔接。先给目录和首篇正文；每次按选定篇目展开。','主题拆分与篇数｜逐篇提纲｜选定篇章写作｜事实核对及修订',company,pick('count','系列篇数',['3','4','5','6','7','8']),pick('part','本次展开',['1','2','3','4','5','6','7','8']),field('reader','目标读者','非专业投资者'),material)
add('wechat-article','公众号文章','从读者问题到初稿、编辑和事实核查','先列读者问题和叙事线，撰写有证据的文章草稿，再分别给出编辑审校与读者反馈。绝不自动发布。','定位读者与问题｜搭建叙事和初稿｜编辑逻辑及数字复核｜读者反馈与修订',field('subject','文章主题','自由现金流为什么重要？','text',True),field('reader','读者','刚开始阅读财报的投资者'),pick('length','目标篇幅',['约 800 字','约 1500 字','约 2500 字']),material)
add('investment-memo-craft','投研报告打磨','整理证据、反方意见与决策边界','保留文稿原始数字及出处，突出商业机制、反证和估值假设，给出修改说明及改写版本。','看清商业机制｜拆分事实与观点｜补反例与估值边界｜结构和排版审校',name,pick('action','处理方式',['审阅并改写','仅审阅','重构提纲']),body)
add('eval-bench','研报质量评测','检查数字、来源、论据与内部一致性','只做单篇文稿评测，引用原句，标出严重性、证据缺口和修改建议，区分规则检查和模型评审，不冒称正式基准分。','口径和算式｜来源追溯｜论证与偏差｜分级修订清单',name,pick('action','检查侧重',['综合质检','数字和来源','逻辑与反证']),body)

def source(k):
    if k not in CAT: raise Issue('技能不存在，请刷新。')
    path=PACKAGES/k/'SKILL.md'
    if not path.is_file() or not path.resolve().is_relative_to(PACKAGES.resolve()):raise Issue('缺少原版技能文件，请检查项目。')
    return path.read_text(encoding='utf-8-sig')
