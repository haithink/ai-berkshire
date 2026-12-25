'use strict';
const paperUI=(()=>{
 const root=document.querySelector('#paper'),$=s=>root.querySelector(s);
 const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 const num=(x,n=2)=>Number.isFinite(x)?x.toLocaleString('zh-CN',{minimumFractionDigits:n,maximumFractionDigits:n}):'—';
 const pct=x=>Number.isFinite(x)?num(100*x)+'%':'—';
 const colors={stocks:'#2159c5',etfs:'#058473',csi300:'#9c6d2e',dividend:'#9b65ad'};
 let data,selected='stocks',query='',timer=0,epoch=0;
 const table=(heads,rows)=>'<div class="paper-scroll"><table><thead><tr>'+heads.map(x=>'<th>'+x+'</th>').join('')+'</tr></thead><tbody>'+rows.map(a=>'<tr>'+a.map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
 function render(){
  const chosen=data.groups.find(g=>g.cohort===selected)||data.groups[0];
  if(!chosen){root.innerHTML='<section class="card"><h2>模拟仓正在初始化</h2><p>服务将保存当前名单并等待下一交易日。</p><button data-load>重新读取</button></section>';return}
  const m=chosen.metrics,last=m.last,positions=new Map((last?.positions||[]).map(p=>[p.code,p]));
  const baselines=data.groups.filter(g=>g.kind==='benchmark');
  root.innerHTML='<section class="card paper-hero"><div class="paper-head"><div><span class="paper-eyebrow">FORWARD PAPER PORTFOLIO</span><h2>跟踪当时的判断</h2><p>冻结候选 · 按实际交易日更新 · 收益与回撤长期留档</p></div><div class="paper-actions"><button type="button" data-load>读取最新结果</button><a href="/api/paper/export" download="模拟仓每日净值.csv">导出净值</a></div></div>'+
  '<div class="paper-note">名单确定于 '+esc(data.created?.slice(0,19).replace('T',' '))+'（北京时间）。'+esc(data.note)+'。'+(!m.days?'当前持有现金，尚无模拟成交。':'')+'</div>'+
  '<small>行情核对到 '+esc(data.calendar||'等待首次核对')+'　最近检查 '+esc(data.checked?.slice(0,19).replace('T',' ')||'等待调度')+
   '　'+(data.busy?'更新中':'服务自动调度')+'</small></section>'+
  '<div class="paper-accounts">'+data.groups.map(g=>'<button type="button" data-group="'+g.cohort+'" aria-pressed="'+(g===chosen)+'"><small>'+esc(g.name)+' · '+g.picks.length+' 个标的</small><b>'+pct(g.metrics.total)+'</b><span>最大回撤 '+pct(g.metrics.mdd)+'　'+g.metrics.days+' 个交易日</span></button>').join('')+'</div>'+
  '<section class="card"><div class="paper-head"><h2>'+esc(chosen.name)+'</h2><span class="paper-chip">'+esc(m.assessment)+'</span></div>'+
   '<div class="paper-stats">'+[['初始虚拟资金',num(chosen.capital)+' 元'],['最新研究资产',num(last?.total??chosen.capital)+' 元'],['可用现金',num(last?.cash??chosen.capital)+' 元'],['年化收益',m.annual==null?'满252个交易日后展示':pct(m.annual)]].map(([k,v])=>'<div><small>'+k+'</small><b>'+v+'</b></div>').join('')+'</div>'+
   '<div class="paper-legend">'+data.groups.map(g=>'<span style="color:'+colors[g.cohort]+'">━ '+esc(g.name)+'</span>').join('')+'</div>'+
   '<canvas id="paper-plot" aria-label="模拟组合与两只基准ETF的累计收益"></canvas>'+
   (!m.days?'<p class="paper-empty">前瞻观察从下一有效交易日开始。曲线将在首个建仓日收盘后出现。</p>':'')+
   table(['累计收益','最大回撤','年化波动','对沪深300超额','对中证红利超额','数据质量'],[[pct(m.total),pct(m.mdd),pct(m.vol),pct(m.excess?.csi300),pct(m.excess?.dividend),esc(m.quality)]])+
   '<h3>阶段表现</h3>'+table(['21个交易日','63个交易日','126个交易日','252个交易日'],[[...['21','63','126','252'].map(k=>pct(m.horizons[k]))]])+
   '<small>短期年化不作展示。126个交易日后，以累计回撤低于20%且同期收益不落后沪深300 ETF 作阶段检查，观察线属于本次研究设定。</small>'+
   (last?.issues?.length?'<details open><summary>数据和建仓异常 · '+last.issues.length+' 项</summary><p>'+last.issues.map(esc).join('，')+'</p></details>':'')+'</section>'+
   '<section class="card"><div class="paper-head"><h2>初始名单与模拟持有</h2><input type="search" aria-label="搜索模拟持仓" placeholder="名称、代码或指数" value="'+esc(query)+'"></div><div id="paper-holdings"></div>'+
   '<small>初始数量按原始价格以100股或份为一手计算。后续研究市值采用复权日收益近似，隐含分红送转再投入，不代表证券账户逐笔持仓重建。</small></section>'+
   '<section class="card"><h2>记录与检验规则</h2><details open><summary>建仓、交易成本与收益口径</summary>'+
   '<p>个股和候选 ETF 各100万元，按标的等额分配预算。ETF 每条指数选择当前规模最大、至少1亿元的一只。不同指数可能高度重叠，行业主题与跨境指数均在实验范围。两只基准各以100万元独立模拟，作为可交易对照。</p>'+
   '<p>名单在决定时冻结，从之后第一个有效 A 股交易日开盘价加万分之2.5滑点模拟买入，佣金万分之2.5、最低5元，向下取整100股或份，不加杠杆。停牌、零成交量或一字行情不模拟成交，最多等待5个交易日，未成交预算保留现金。建仓后买入持有，本期不自动卖出或再平衡，现金不计息，未扣期末假想卖出成本。</p>'+
   '<p>优先读取本地日线，缺失时取腾讯公开的原始与前复权行情。复权收益是分红送转处理的近似，配股和复杂公司行动可能产生偏差。行情缺失时沿用上次估值并标记，相关日期的回撤可能低估，基准不完整时不计算超额。</p></details>'+
   '<details><summary>每天如何运行与恢复</summary><p>本机 AI Berkshire 服务在北京时间16:15后核对当日收盘日线，借助上证指数实际日线确认交易日，不用周一至周五代替节假日日历。休眠或关机期间无法运行，服务恢复后补抓缺失区间。更新失败2分钟后重试。每日筛选结果另行记录，原组合保留最初名单。公开日线最多回看约640个交易日，长时间离线或退市数据不足时显示缺口。</p><p>过程和原始入选依据存于D盘，另有本地恢复快照。更新只访问行情和本地数据，不调用付费投研模型。</p></details>'+
   '<details><summary>近期候选变化记录</summary>'+table(['观察日期','个股候选','指数候选'],data.observations.map(o=>[esc(o.day),o.stocks,o.indices]))+'</details>'+
   '<details><summary>更新日志</summary>'+table(['时间','记录'],data.events.map(e=>[esc(e.at.slice(0,19).replace('T',' ')),esc(e.message)]))+'</details>'+
   (data.errors.length?'<p class="paper-warn">'+data.errors.map(esc).join('，')+'</p>':'')+'</section>';
  $('#paper-holdings').innerHTML=table(['标的 / 入选依据','原定权重','初始数量','建仓日期','分配资产（含现金）','累计收益','最大回撤','状态'],chosen.picks.filter(p=>(p.code+p.name+JSON.stringify(p.reason)).toLowerCase().includes(query.toLowerCase())).map(p=>{
    const r=p.reason,pos=positions.get(p.code),budget=chosen.capital*p.weight,value=(pos?.value||0)+(budget-(pos?.spent||0)),state=({holding:'已模拟建仓',pending:'待建仓',unfilled:'未能建仓，现金保留'})[pos?.state]||'待建仓';
    const reason=r.indexName?r.indexName+' · 估值分数 '+num(r.score):r.benchmark?'同期被动基准':'安全边际 '+pct(r.margin/100)+' · '+r.basis+'分位 '+pct(r.rank/100)+' · 四角色 '+(r.score??'待研究');
    return ['<b>'+esc(p.name)+'</b><small>'+esc(p.code)+' · '+esc(reason)+'</small>',pct(p.weight),pos?.shares?num(pos.shares,0):'—',esc(pos?.fill||'—'),num(value),pct(value/budget-1),pct(pos?.metrics?.mdd??0),esc(state)];
  }));
  draw();
 }
 function draw(){
  if(!data?.groups)return;
  const canvas=$('#paper-plot');if(!canvas)return;
  const n=Math.max(...data.groups.map(g=>g.curve.length));
  if(!n){canvas.hidden=true;return}
  const dates=[...new Set(data.groups.flatMap(g=>g.curve.map(p=>p.day)))].sort(),ys=data.groups.flatMap(g=>[0,...g.curve.map(p=>p.total/g.capital-1)]);
  const min=Math.min(...ys),max=Math.max(...ys),pad=Math.max(.01,(max-min)*.12),low=min-pad,high=max+pad;
  const w=canvas.clientWidth,h=270,ratio=devicePixelRatio||1;canvas.width=w*ratio;canvas.height=h*ratio;
  const c=canvas.getContext('2d');c.scale(ratio,ratio);c.font='12px Microsoft YaHei, sans-serif';
  const x=j=>50+(w-100)*j/Math.max(1,dates.length),y=v=>h-35-(v-low)/(high-low)*(h-55);
  for(let i=0;i<=4;i++){let v=low+(high-low)*i/4;c.fillStyle='#5d7186';c.textAlign='right';c.fillText(pct(v),45,y(v)+4);c.beginPath();c.strokeStyle='#e4ebf2';c.moveTo(50,y(v));c.lineTo(w-15,y(v));c.stroke()}
  data.groups.forEach(g=>{c.strokeStyle=colors[g.cohort];c.lineWidth=g.cohort===selected?2.8:1.5;c.beginPath();c.moveTo(x(0),y(0));g.curve.forEach(p=>c.lineTo(x(dates.indexOf(p.day)+1),y(p.total/g.capital-1)));c.stroke()});
  c.fillStyle='#50657a';c.textAlign='center';c.fillText('建仓前',x(0),h-10);c.fillText(dates.at(-1),x(dates.length),h-10);
 }
 async function pull(token){
  try{
   const r=await fetch('/api/paper/status',{cache:'no-store'}),x=await r.json();
   if(token!==epoch)return;
   if(!r.ok)throw Error(x.error||'读取未完成');data=x;render();
   if(data.busy)timer=setTimeout(()=>pull(token),3000)
  }catch(e){if(token===epoch)root.innerHTML='<section class="card"><h2>暂时无法读取模拟仓</h2><p>'+esc(e.message)+'</p><button data-load>重试</button></section>'}
 }
 root.addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return;if('load' in b.dataset){clearTimeout(timer);pull(epoch)}else if(b.dataset.group){selected=b.dataset.group;render()}});
 root.addEventListener('input',e=>{if(e.target.matches('input[type=search]')){query=e.target.value;const at=e.target.selectionStart;render();const field=$('input[type=search]');field.focus();field.setSelectionRange(at,at)}});
 window.addEventListener('resize',()=>{if(!root.hidden)draw()});
 return ()=>{clearTimeout(timer);epoch++;root.innerHTML='<section class="card">正在读取模拟仓记录…</section>';pull(epoch)}
})();
function paperPage(){paperUI()}
