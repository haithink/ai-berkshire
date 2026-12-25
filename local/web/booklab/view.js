'use strict';
const $=id=>document.getElementById(id),D=JSON.parse($('payload').textContent),dates=D.dates,T=D.tests,B=D.bench;
const keys=Object.keys(T),bk=Object.keys(B),online=location.origin==='http://127.0.0.1:18761' && location.pathname==='/booklab',id=D.id;
const esc=v=>String(v??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const pct=v=>v==null?'—':(100*v).toFixed(2)+'%',num=(v,n=2)=>v==null?'—':v.toLocaleString('zh-CN',{maximumFractionDigits:n,minimumFractionDigits:n});
const opts=(a,o={})=>a.map(k=>'<option value="'+esc(k)+'">'+esc(o[k]?k+' · '+o[k]:k)+'</option>').join('');
const tbl=(h,rows)=>'<table><thead><tr>'+h.split(' ').map(x=>'<th>'+x+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+r.map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('')+'</tbody></table>';
const label=c=>c+' '+(D.names[c]||'');
const rules={
A1:'《投资要义》可核实子集。四大审计历史缺失，仅纳入净资产大于500亿元的豁免企业。市场 PB 不可确认或达到2时暂停新增。',
A2:'《投资要义》放宽版。取消四大审计要求，保留市场 PB 过滤。与 A1 的差异也包含企业规模效应。',
A3:'沿用 A1 审计豁免池，取消市场 PB 过滤。与 A1 比较时需考虑早期数据缺口造成的空仓。',
A4:'补充对照。取消审计要求和市场 PB 过滤，保留十年历史、净资产、分红、三因子排名与行业上限。',
B1:'《笑傲牛熊》收盘首次突破前26周高点，放量、相对强弱及指数趋势达标。第四阶段退出，最多10只股票。',
B2:'B1 加入8%收盘止损。触发后下一可交易日开盘卖出，实际损失可超过8%。',
B3:'B1 加入14周平均真实波幅。止损线上移至持仓最高日收盘减3倍周 ATR，收盘触发，下一可交易日执行。',
C1:'A4 同口径候选前100，按价值排名选择第二阶段或有效突破者，最多15只股票。第四阶段或季度落选退出。',
C2:'初始资金各半分配给 A1 和 B1，每季度调回等权。受整手、停牌和子账户现金限制，权重允许偏离。'};
$('sub').textContent=dates[1]+' 至 '+dates.at(-1)+'　 ·　'+(dates.length-1)+' 个交易日　 ·　初始 '+num(D.cap/10000,0)+' 万元　 ·　批次 '+id;
$('strategy').innerHTML=opts(keys,D.labels);$('ref').innerHTML=opts(bk);$('ref').value='沪深300全收益';
$('warn').textContent='数据限制　历史审计机构不完整，A1、A3 仅检验净资产豁免子集。'+D.quality.length+' 个季度中有 '+D.quality.filter(x=>x[4]==null).length+' 个无法确认市场 PB。A1 首笔成交在 '+(T.A1.stats.first||'区间外')+'，空仓期会影响年化与回撤。退市股分红记录不完整，价值筛选存在幸存者偏差。';
const entries=Object.entries({...T,...B});
$('summary').innerHTML=tbl('策略或基准 年化收益 累计收益 最大回撤 夏普 年化差¹ 交易笔数 年换手 双倍成本年化',entries.map(([k,v])=>{
 let s=v.stats;return [T[k]?'<button data-k="'+k+'">'+esc(k+'　'+D.labels[k])+'</button>':esc(k),pct(s.annual),pct(s.total),pct(s.mdd),num(s.sharpe),pct(s.annual-B['沪深300全收益'].stats.annual),s.trades??'—',pct(s.turnover),pct(v.stress?.annual)]
}));
$('insight').innerHTML='<p class="hint small">¹ 与沪深300全收益的年化收益率之差。A 组为《投资要义》，B 组为《笑傲牛熊》，C 组为组合实验。A4 是补充对照。所有策略独立使用同一初始资金。</p>';
$('summary').onclick=e=>{let k=e.target.dataset.k;if(k){$('strategy').value=k;update();$('perf').scrollIntoView()}};
$('segments').innerHTML=tbl('策略 2013–19 2020–23 2024至期末 2019至期末 2014–15 2018 2019–21 2022–23',entries.map(([k])=>[esc(k),...D.segments[k].map(pct)]));
function experiments(xs){return tbl('参数 年化收益 累计收益 最大回撤 夏普 交易笔数',xs.map(([k,s])=>[esc(k),pct(s.annual),pct(s.total),pct(s.mdd),num(s.sharpe),s.trades]))}
$('sensitivity').innerHTML=experiments(D.extra);$('early').innerHTML=experiments(D.early);
$('quality').innerHTML=tbl('信号日 上市数 当日估值 市值覆盖 市场PB 市值未知 缺名称史 识别ST 低PB候选 缺利润史 豁免合格 放宽合格 审计待核',D.quality.map(r=>r.map((v,i)=>i===3?pct(v):i===4?num(v,3):esc(v))));
$('method').innerHTML='<p>按当时上市与退市日期建立股票池，含退市代码。估值仅用同日样本。市值分母补入停牌股最近已知市值，市值缺失、PB 有效市值覆盖不足 99% 时暂停新增。缺历史名称者无法完整恢复 ST 身份。未用今日审计机构补历史记录。</p>'+
'<p>价值筛选要求 0＜PB≤1.5、近十年可见 PB 曾超过1、合并净资产至少100亿元、过去365日已派息。最新完整年度归母利润与现金分红不得超过此前十年各自合计。五月起使用上年年报，之前用上上年。按 PB、PE 升序和股息率降序名次加总，非正 PE 排末。目标30只股票，行业最多6席，按模拟总资产每股 1/30 配置，价格漂移可能使行业超过20%。</p>'+
'<p>财报使用公告日，历史版本可能追溯修订。行业使用上一年末申万分类快照。分红库不覆盖全部退市股，分红冲突排除，已有记录中的空年度按无已实施派息估算。财务缺项不补利润。A 组每季度调整，市场门槛关闭时只清理落选股。观察期末按市值计价，不强平。</p>'+
'<p>周线要求连续34个完整交易周。周收盘站上非下行30周均线，首次突破前26周高点，量比前4周均值至少2倍，13周收益胜过沪深300价格指数，且指数站上上行30周线。按相对强弱优先建仓。跌破30周均线且均线4周变化低于−1%时退出。数据断周可能延后退出。信号使用从过去向当日累积的除权因子。</p>'+
'<p>成交使用下一可交易日未复权开盘价，先卖后买，遵守 T+1 与整手限制。按前一交易量1%限量，开盘封板不追，买单无报价最多保留5日，清仓单持续尝试。佣金万2.5最低5元，滑点单边万5，印花税按历史调整。未模拟逐笔队列、过户费和红利税。涨跌幅采用板块近似规则。</p>'+
'<p>按除息日确认应收、支付日入账，送转调整股数。部分公司行动用因子折股近似。000748 于2017年1月18日每0.5424股换1股000066，次一可成交日退出，依据深交所公告 2017-014。其他无法处置的退市按零回收。季末、月末均按交易日。无风险收益取0，单边换手按买卖总额的一半，胜率按已结束的持仓周期。</p>';
const colors=['#086e68','#cf8036','#5865ae','#ac476a','#568ca6'];
$('insight').insertAdjacentHTML('beforeend','<p><b>和红利指数比</b>　A4、C1 的年化收益率之差分别为 '+num((T.A4.stats.annual-B['中证红利全收益'].stats.annual)*100)+' 和 '+num((T.C1.stats.annual-B['中证红利全收益'].stats.annual)*100)+' 个百分点（负数为落后）。两者均未使用审计和市场 PB 门槛，不能据此判断原书完整规则能跑赢指数。</p>');
function graph(box,series){
 const el=$(box);el.innerHTML='<div class="leg"></div><canvas></canvas>';
 const cv=el.lastChild,ctx=cv.getContext('2d'),w=cv.clientWidth,h=cv.clientHeight,ratio=window.devicePixelRatio||1;
 cv.width=Math.round(w*ratio);cv.height=Math.round(h*ratio);ctx.scale(ratio,ratio);
 const lines=series.map(([name,data],i)=>({name,data,color:colors[i]}));
 function paint(i){
   ctx.clearRect(0,0,w,h);let x=draw(ctx,w,h,lines);ctx.fillStyle='#607781';ctx.font='11px system-ui';ctx.textAlign='center';
   let n=Math.max(1,Math.floor((w-90)/125));for(let k=0;k<=n;k++){let j=Math.round(k*(dates.length-1)/n);ctx.fillText(dates[j].slice(0,7),Math.min(w-27,x(j)),h-7)}
   if(i!=null){ctx.strokeStyle='#8ba2a7';ctx.beginPath();ctx.moveTo(x(i),20);ctx.lineTo(x(i),h-30);ctx.stroke()}
   i??=dates.length-1;el.firstChild.innerHTML=dates[i]+lines.map(l=>'<b style="color:'+l.color+'">'+esc(l.name)+' '+pct(l.data[i])+'</b>').join('')
 }
 paint();cv.onmousemove=e=>paint(Math.min(dates.length-1,Math.max(0,Math.round((e.offsetX-64)/(w-84)*(dates.length-1)))));cv.onmouseleave=()=>paint();
}
const current=()=>T[$('strategy').value];
function annualChart(years,bench,name){
 const labels=Object.keys(years),scale=Math.max(.01,...[...Object.values(years),...Object.values(bench)].map(Math.abs));
 $('annual').innerHTML='<p class="hint"><b style="color:#086e68">■ 所选策略</b>　<b style="color:#bb762f">■ '+esc(name)+'</b>　·　柱长按收益绝对值，零线左负右正</p>'+labels.map(y=>{
   let bar=(v,c)=>'<div style="position:relative;height:9px;margin:2px;background:linear-gradient(to right,transparent 49.8%,#c4cecf 49.8% 50.2%,transparent 50.2%)"><i style="position:absolute;height:100%;background:'+c+';left:'+(50+Math.min(0,v)*50/scale)+'%;width:'+Math.abs(v)*50/scale+'%"></i></div>';
   return '<div style="display:grid;grid-template-columns:48px 1fr 76px 76px;text-align:right;gap:4px;font-size:12px;margin:5px 0"><b>'+esc(y)+'</b><div>'+bar(years[y],'#086e68')+bar(bench[y],'#cf8036')+'</div><span>'+pct(years[y])+'</span><span>'+pct(bench[y])+'</span></div>'
 }).join('')
}
function charts(){
 let r=current(),n=r.nav,ref=$('ref').value,b=B[ref].nav,peak=n[0],k=$('strategy').value;
 annualChart(r.stats.years,B[ref].stats.years,ref);
 graph('nav',[[k,n.map(x=>x/D.cap-1)],[ref,b.map(x=>x/D.cap-1)]]);
 graph('dd',[['回撤',n.map(x=>x/(peak=Math.max(peak,x))-1)]]);
 graph('active',[['与基准之差',n.map((x,i)=>(x-b[i])/D.cap)]]);
 graph('expo',[['占总资产',n.map((x,i)=>1-r.cash[i]/x)]]);
 graph('roll',[1,3,5].map(y=>[y+'年',n.map((v,i)=>i<y*252?null:v/n[i-y*252]-1)]))
}
function bars(id,rows,fmt){
 const mx=Math.max(1e-8,...rows.map(x=>Math.abs(x[1])));
 $(id).innerHTML=rows.map(([n,v])=>'<div><span>'+esc(n)+'</span><div><i class="bar" style="background:'+(id==='pnl'&&v>0?'#c25a49':'#188575')+';width:'+Math.abs(v)/mx*100+'%"></i></div><strong>'+fmt(v)+'</strong></div>').join('')||'本期空仓'
}
function sector(){let o=current().sectors.find(x=>x[0]===$('month').value)[1];bars('sector',Object.entries(o).sort((a,b)=>b[1]-a[1]),pct)}
$('month').onchange=sector;
function update(){
 const k=$('strategy').value,r=T[k],s=r.stats;
 document.querySelectorAll('[data-k]').forEach(x=>x.closest('tr').classList.toggle('current',x.dataset.k===k));
 $('name').textContent=k+'　'+D.labels[k];$('rule').textContent=rules[k];
 $('stats').innerHTML=Object.entries({'期末权益 / 万元':num(r.nav.at(-1)/1e4),'年化收益':pct(s.annual),'最大回撤':pct(s.mdd),'夏普比率':num(s.sharpe),'平仓胜率':pct(s.win),'盈亏比':num(s.payoff),'平均仓位':pct(s.exposure)}).map(([a,b])=>'<div class="card"><small>'+a+'</small><b>'+b+'</b></div>').join('');
 $('more').innerHTML=tbl('Alpha Beta 波动率 索提诺 卡玛 信息比率 最长水下日 最差月 最差年 连亏 平均持仓日 平均股数 总费用含滑点',[[pct(s.alpha),num(s.beta),pct(s.vol),num(s.sortino),num(s.calmar),num(s.ir),s.recovery,pct(s.worst_month),pct(s.worst_year),s.streak,num(s.duration,1),num(s.stocks,1),num(s.fee)]])+'<small>风险指标固定对比沪深300全收益。图表基准可单独切换。最长水下日含期末尚未修复区间。</small>';
 $('heat').innerHTML=heat(s.months);charts();
 const pn=Object.entries(r.pnl).sort((a,b)=>b[1]-a[1]);bars('pnl',(pn.length>10?[...pn.slice(0,5),...pn.slice(-5)]:pn).map(([c,v])=>[label(c),v]),x=>num(x,0));
 function hist(id,f,cut,labels){const ns=labels.map(a=>[a,0]);r.closed.forEach(x=>ns[cut.filter(y=>x[f]>=y).length][1]++);bars(id,ns,x=>x)}
 hist('hist',4,[-.3,-.1,0,.1,.3],['低于−30%','−30% 至 −10%','−10% 至 0','0 至 10%','10% 至 30%','30% 及以上']);
 hist('duration',5,[5,20,60,120,250],['不足5日','5–19日','20–59日','60–119日','120–249日','至少250日']);
 $('month').innerHTML=opts(r.sectors.map(x=>x[0]).reverse());sector();records()
}

const types={trades:['成交','信号日 成交日 代码与名称 方向 数量 成交价 佣金 印花税 滑点 原因 依据 策略',2],fails:['未成交记录','信号日 尝试日 代码与名称 原因',2],closed:['已平仓','代码与名称 开始 结束 损益 收益率 交易日 策略',0],snapshots:['月末持仓','日期 代码与名称 数量 市值 权重 行业 策略',1],events:['公司行动','日期 代码与名称 事项 金额或换算值 新增股数',1],pending:['期末待处理','策略 代码与名称 信号日 目标金额 原因 依据',1],nav:['每日净值','日期 总权益 现金 持股数 沪深300全收益',-1]};
$('kind').innerHTML=Object.keys(types).map(k=>'<option value="'+k+'">'+types[k][0]+'</option>').join('');
function download(blob,name){let a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000)}
function records(){
 let r=current(),k=$('kind').value,[title,h,col]=types[k],q=$('filter').value.trim().toLowerCase();
 let a=k==='nav'?dates.map((t,i)=>[t,r.nav[i],r.cash[i],r.count[i],B['沪深300全收益'].nav[i]]):r[k];
 let rows=a.map(x=>x.map((v,j)=>j===col?label(v):j===4&&['snapshots','closed'].includes(k)?pct(v):v)).filter(x=>!q||x.join(' ').toLowerCase().includes(q)).reverse();
 $('recordCount').textContent=rows.length+' 条　·　最近记录在前　·　名称用当前或退市名称标识，仅代码用于匹配';
 $('records').innerHTML=tbl(h,rows.map(x=>x.map(esc)));
 $('csv').onclick=()=>download(new Blob(['\uFEFF'+[h.split(' '),...rows].map(x=>x.map(v=>'"'+(typeof v==='string'&&/^[=+@-]/.test(v)?"'":'')+String(v).replaceAll('"','""')+'"').join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'}),$('strategy').value+'-'+title+'.csv')
}
$('filter').oninput=records;$('kind').onchange=records;$('strategy').onchange=update;$('ref').onchange=charts;
let tm;window.onresize=()=>{clearTimeout(tm);tm=setTimeout(charts,150)};
$('strategy').value='C1';update();
if(D.repair){
 const q=D.auditRows,div=D.repair.div,gate=x=>x<2,valid=q.filter(x=>x[2]!=null),off=q.filter(x=>gate(x[2])!==gate(x[4]));
 $('warn').textContent='历史估值已重建　'+valid.length+'/'+q.length+' 季可判定市场 PB，'+valid.filter(x=>gate(x[2])).length+' 季允许新增。退市分红已补拉，仍有 '+div.noRecords.length+' 家未返回实施记录。A1、A3 仅验证审计豁免子集。低波指数发布前的历史含事后回算。';
 const sections=[['validation','修复验证'],['same','发布后对比'],['funds','场内 ETF']];
 const nav=document.querySelector('nav');
 sections.forEach(([a,n])=>{const link=document.createElement('a');link.href='#'+a;link.textContent=n;nav.insertBefore(link,nav.querySelector('a[href="#perf"]'))});
 $('compare').insertAdjacentHTML('afterend',sections.map(([a,n])=>'<section id="'+a+'"><h2>'+n+'</h2></section>').join(''));
 const append=(a,h)=>$(a).insertAdjacentHTML('beforeend',h);
 const table=(h,rows)=>'<div class="scroll">'+tbl(h,rows)+'</div>';
 const before=(v,k)=>pct(v[k]?.[0]);
 append('validation','<p>保留同一批历史名称与成交规则，依次更换估值、分红。表内均为年化收益。未使用市场门槛的策略不重复计算指数替代列。</p>'+
 table('组合 原PB及旧分红 修复PB及旧分红 修复PB及新分红 中证全指PB及新分红 买过后退市公司数',keys.map(k=>{let v=D.runs[k];return [k,before(v,'noRepair'),before(v,'noDiv'),'<b>'+before(v,'final')+'</b>',before(v,'proxy'),T[k].delisted.length]}))+
 '<p>理杏仁退市公司分红共 '+div.requests+' 批，覆盖 '+div.issuers+' 个有效上市区间，'+div.withRecords+' 家返回 '+div.implemented+' 条实施记录，其中 '+div.paid+' 条现金派息。'+div.invalid+' 条日期倒置记录剔除，重复方案按代码与除权日去重，冲突不采用。空响应不证明从未派息。</p>'+
 '<details><summary>无实施记录的代码</summary>'+esc(div.noRecords.join('、'))+'</details>'+
 '<h3>市场 PB 逐季核对</h3><p>沿用前值和更新净资产在 '+q.filter(x=>gate(x[2])===gate(x[3])).length+' 个季度得出相同开关。中证全指与全 A 在 '+off.length+' 季判断不同。数值显示四位，比较使用未舍入值。</p>'+
 table('季度末 原全A 修复全A 沿用前值 中证全指 市值覆盖 缺当日或无效 更新权益 新股 全A决策',q.map(x=>[x[0],...x.slice(1,5).map(v=>num(v,4)),pct(x[5]),x[6]+x[8],x[7],x[8],gate(x[2])?'允许新增':'暂停新增']))+
 '<p class="hint">旧代码 000022 衔接 001872。缺同日报价时只在市场估值中沿用此前有效市值，若有新财报则用当时已披露的归母净资产更新。新股用原价乘已披露总股本估算覆盖分母。市值覆盖包括重建项，不能视作同日实测率。选股和模拟成交未使用补价。</p>');
 append('same','<p>中证红利低波动 H30269 于 2013-12-19 发布，红利低波动100 930955 于 2017-05-26 发布。下表从共同发布日收盘或所选回测期初开始截取连续净值，避免使用发布前的指数回算段。</p>');
 const opt=Object.keys(D.common);
 if(opt.length){
 append('same','<div class="flex">起算日 <select id="compareDate">'+opts(opt)+'</select></div><div id="commonTbl"></div>');
 let view=()=>{const s=D.common[$('compareDate').value];$('commonTbl').innerHTML=table('策略或全收益指数 年化收益 最大回撤 夏普 累计收益',Object.entries(s).map(([k,x])=>[esc(k),pct(x[0]),pct(x[1]),num(x[2]),pct(x[3])]))};
 $('compareDate').onchange=view;view()
 }
 append('same','<h3>跑赢指数的滚动窗口占比</h3><p class="hint">各指数从发布后起算。重叠窗口每次移动一个交易日，1、3、5 年按 252、756、1260 个交易日计算。样本不足显示横线。</p>'+table('组合 指数 1年 3年 5年',keys.flatMap(k=>Object.entries(D.rollingWin[k]).map(([n,a])=>[k,esc(n),...a.map(pct)]))));
 const et=D.etfs.slice().sort((a,b)=>a.periods[0].te-b.periods[0].te);
 append('funds','<p>理杏仁中证红利 000922 跟踪基金快照 '+et[0].date+'。剔除联接、增强和场外份额。合同跟踪中证红利指数，比较时按现金分红再投入的净值与中证红利全收益序列计算。</p>'+
 '<div class="flex"><label>比较窗口 <select id="span"><option value="0">252 个交易日</option><option value="1">504 个交易日</option><option value="2">756 个交易日</option></select></label><span id="spanhint" class="hint"></span></div><div id="fundTbl"></div>'+
 '<p><b>跟踪稳定性</b>　易方达 515180 在三个观察窗口内的年化跟踪误差均最低。博时 515890 在 756 个交易日的累计收益更接近指数，但日收益偏差波动更大。误差与累计收益差是不同指标。</p>'+
 '<p class="hint">点击名称查看基金产品资料概要。综合费率来自各基金更新文件的年化估算，可能随规模或费用变化，已反映在历史净值中，无须再次扣减。场内佣金、买卖价差和投资者实际分红再投资时点另计。成交额及收盘绝对折溢价为截至 2026-12-23 的 20 日均值。</p>'+
 '<details><summary>数据和公式</summary><p>日总收益＝（当日单位净值＋当日每份现金分红）÷ 前日单位净值 − 1。每份分红据累计净值与单位净值之差的变化还原，并与已披露涨幅核对。跟踪误差为基金与全收益指数日收益差的样本标准差乘 √252。区间收益差为基金累计收益减指数累计收益，单位百分点。与合同披露的价格指数跟踪误差口径不同。</p>'+et.map(v=>'<p>'+esc(v.code)+'　<a href="'+esc(v.url)+'" target="_blank" rel="noreferrer">基金概况</a>　<a href="'+esc(v.navurl)+'" target="_blank" rel="noreferrer">净值数据</a>　<a href="'+esc(v.marketurl)+'" target="_blank" rel="noreferrer">场内行情</a></p>').join('')+'</details>');
 function renderETF(){
  const j=+$('span').value,ref=et[0].periods[j];
  $('spanhint').textContent=ref.start+' 至 '+ref.end+'　全收益指数 '+pct(ref.index);
  $('fundTbl').innerHTML=table('基金 年化跟踪误差 累计收益差 管理＋托管 综合费率 规模(亿) 日均成交(万) 绝对折溢价 净值收益 相关系数',
    et.map(v=>{const x=v.periods[j];return ['<a href="'+esc(v.doc)+'" target="_blank" rel="noreferrer">'+esc(v.code+' '+v.name)+'</a>',pct(x?.te),x?num(100*x.diff,3)+' 个百分点':'—',num(v.rate[0]+v.rate[1])+'%',num(v.allin)+'%',num(v.size),num(v.turnover*10000,0),pct(v.premium),pct(x?.fund),num(x?.corr,5)]}))
 }
 $('span').onchange=renderETF;renderETF();
 $('method').innerHTML=$('method').innerHTML.replace('估值仅用同日样本。市值分母补入停牌股最近已知市值','股票排名仅用同日样本。市场估值另按修复验证中列明的规则处理').replace('分红库不覆盖全部退市股','补拉退市分红后仍有空响应').replace('其他无法处置的退市','600068 于 2021-09-13 摘牌后以最后市值记账，2021-09-28 每股换 4.4337 股 601868，次一可成交日退出。其他无法处置的退市');
 $('rule').textContent=rules[$('strategy').value];
 if(location.hash && ['#validation','#same','#funds'].includes(location.hash))document.getElementById(location.hash.slice(1)).scrollIntoView()
}
if(online){
 if(window.BuyCandidates){
   const panel=document.createElement('section'),link=document.createElement('a');
   panel.id='candidates';link.href='#candidates';link.textContent='当前买入候选';
   document.querySelector('nav').prepend(link);
   ($('funds')||$('compare')).after(panel);
   window.BuyCandidates.mount(panel);
   if(location.hash==='#candidates')panel.scrollIntoView();
 }
 $('runbox').hidden=false;
 $('export').innerHTML='<a href="/#backtest">返回回测</a><a href="/booklab/download?id='+id+'&type=html" download="四书策略-'+id+'.html">独立 HTML</a><a href="/booklab/download?id='+id+'&type=zip" download="BookLab-'+id+'.zip">源码与 CSV</a>';
 $('year').innerHTML=opts([2013,2019,2020,2024]);$('year').value=dates[1].slice(0,4);$('capital').value=String(D.cap);
 $('history').onchange=()=>location.href='/booklab?id='+$('history').value;
 async function get(url,options){let r=await fetch(url,options);let x=await r.json();if(!r.ok||x.error)throw Error(x.error||'请求失败');return x}
 async function poll(){
  try{let s=await get('/api/booklab/status');$('run').disabled=s.busy;
  $('history').innerHTML=opts(s.ids);$('history').value=id;
  $('state').textContent=s.note||'';if(s.busy)setTimeout(poll,4000);
  else if(s.ids.length&&s.ids[0]!==id)$('state').innerHTML+='<a href="/booklab">查看最新报告</a>'
  }catch(e){$('state').textContent=e.message}
 }
 $('run').onclick=async()=>{try{$('run').disabled=true;let key=(await get('/api/init')).key;
 await get('/api/booklab/run',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace':key},body:JSON.stringify({year:+$('year').value,cap:+$('capital').value})});poll()
 }catch(e){$('run').disabled=false;$('state').textContent=e.message}};
 poll()
}
