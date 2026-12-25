'use strict';
const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)];
const paths={dashboard:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',star:'M12 2.7l2.9 6 6.7 1-4.8 4.7 1.1 6.6-5.9-3.1L6.1 21l1.1-6.6-4.8-4.7 6.7-1Z',files:'M7 3h10l4 4v12H7z M16 3v5h5 M3 7v15h14 M10 11h7m-7 4h5',book:'M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14',shield:'M12 2 3.5 5v6q0 7 8.5 11 8.5-4 8.5-11V5Z M8 12l3 3 5-6',panel:'M4 3.5h16q1.5 0 1.5 1.5v14q0 1.5-1.5 1.5H4q-1.5 0-1.5-1.5V5q0-1.5 1.5-1.5 M9 4v16',calendar:'M5 5h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V7q0-2 2-2 M7 3v4m10-4v4M3 10h18',help:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0 M9 9a3 3 0 1 1 4.5 2.6Q12 12.4 12 14 M12 17h.01',search:'M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0 M16 16l5 5',sliders:'M3 7h3m4 0h11M3 17h11m4 0h3M10 7a2 2 0 1 1-4 0 2 2 0 0 1 4 0 M18 17a2 2 0 1 1-4 0 2 2 0 0 1 4 0',cpu:'M5 5h14v14H5z M9 9h6v6H9z M9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3',spark:'M10 3q1 8 8 9-7 1-8 9-1-8-8-9 7-1 8-9Z M19 2v6m-3-3h6 M19 16v5m-2.5-2.5h5',history:'M3 11a9 9 0 1 1 2 7M3 5v6h6 M12 7v5l3 2',right:'M9 5l7 7-7 7',close:'M5 5l14 14M5 19 19 5',refresh:'M3 10a9 9 0 0 1 15-5l3 3m0-6v6h-6 M21 14a9 9 0 0 1-15 5l-3-3m0 6v-6h6',up:'M12 21V3m-7 7 7-7 7 7',down:'M12 3v18m-7-7 7 7 7-7',overview:'M21 12c0 5-4 9-9 9s-9-4-9-9 4-9 9-9v9z M15.5 2.5q5.5 1.5 6 6.5h-6z',finance:'M3 3v18h18M8 16v-5m5 5V5m5 11V8',quality:'M5 4h11l3 3v13H5zM9 4V2h6v2 M9 10h6m-6 5 2 2 4-4',file:'M5 3h10l4 4v14H5z M14 3v5h5 M9 12h6m-6 4h4',download:'M12 2v13m-5-5 5 5 5-5M3 15v6h18v-6',whale:'M2 10C4 6 8 6 12 9c3 2 5 4 7 2-2-1-3-4-2-5 2 2 3 2 5 1 1 4-1 6-3 7-2 6-10 7-14 2-2-2-3-4-3-6Z M5 10q3-1 6 3t7 1M7 12h.2'};
function icon(name){return `<svg aria-hidden="true" class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[name]}"/></svg>`}
$$('[data-i]').forEach(n=>n.outerHTML=icon(n.dataset.i));
$('#mtn').innerHTML=`<svg viewBox="0 0 212 180" preserveAspectRatio="none"><defs><linearGradient id="mesh" x2="0" y2="1"><stop stop-color="#427eff"/><stop offset="1" stop-color="#204393" stop-opacity="0"/></linearGradient></defs>${[0,1].map(l=>Array.from({length:30},(_,i)=>`<path d="${Array.from({length:110},(_,j)=>{let x=j*2, y=118+i*2.5+Math.sin(x/35+i*.045)*14- (l?52:85)*Math.exp(-(((x-(l?50:158)+i*(l?-2:1))/50)**2))+Math.cos(j/7+i*.06)*6;return (j?'L':'M')+x+','+y.toFixed(1)}).join('')}" stroke="#427bfb" stroke-opacity="${.4-i*.012}" stroke-width=".75" fill="none"/>`).join('')).join('')}</svg>`;
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const drawing=`<svg class="drawing" viewBox="0 0 94 72" fill="none"><ellipse cx="47" cy="63" rx="35" ry="5" fill="#f0f4fc"/><g transform="rotate(11 50 34)"><rect x="35" y="9" width="36" height="48" rx="4" fill="#e4edff" stroke="#c3d5ff"/></g><rect x="24" y="14" width="37" height="47" rx="4" fill="#f6f9ff" stroke="#a7c0ff"/><path d="m31 37 7-7 5 4 10-11M31 44h22m-22 6h16" stroke="#8aaefa" stroke-width="2.2" stroke-linecap="round"/><path d="M14 24h7m-3.5-3.5v7M74 41h8m-4-4v8" stroke="#a6bff7" stroke-width="2" stroke-linecap="round"/></svg>`;
const readLocal=k=>{try{return JSON.parse(localStorage.getItem('brk:'+k)||'[]')}catch{return []}}, save=(k,v)=>localStorage.setItem('brk:'+k,JSON.stringify(v));
const info={overview:['综合速览','经营表现、盈利质量与估值'],finance:['财报解读','收入利润、现金流与负债'],quality:['质量筛选','七项指标排查经营风险']};
let key='',stock=null,mode='overview',engine='local',range=3,tab='data',page='home',historyRows=[],watch=readLocal('watch'),recent=readLocal('recent'),requestId=0,busy=false,loading=false,toastId,opened=null,ticket='',pageNo=0,canAI=false;
const dialog=$('#dialog');
function toast(msg){$('#toast').textContent=msg;$('#toast').hidden=false;clearTimeout(toastId);toastId=setTimeout(()=>$('#toast').hidden=true,3600)}
function warn(msg){$('#warning').hidden=!msg;$('#warning').textContent=msg}
async function api(path,body){let r;try{r=await fetch('/api/'+path,body?{method:'POST',headers:{'Content-Type':'application/json','X-Workspace':key},body:JSON.stringify(body)}:{})}catch{throw Error('无法连接工作台，请重新启动 AI-Berkshire.cmd。')}let obj=await r.json();if(!r.ok)throw Error(obj.error||'服务已重新启动，请刷新页面。');return obj}
function meta(){ $('#nw').textContent=watch.length||'';$('#nh').textContent=historyRows.length||'';$('#recent').innerHTML=recent.map(x=>`<button data-code="${esc(x.code)}">${esc(x.name)}<small>${esc(x.code)}</small></button>`).join('');$('.recent').hidden=!recent.length }
function goPage(p,skipSkill=false){page=p;for(const k of ['home','watch','library','skills','portfolio','data','backtest','settings','market','paper'])$('#'+k).hidden=k!==p;$$('nav button').forEach(n=>n.classList.toggle('active',n.dataset.page===p));$('h1').textContent={paper:'模拟仓跟踪',market:'全市场研究',settings:'密钥与计费',home:'投研工作台',portfolio:'我的持仓诊断',data:'本地数据中心',backtest:'本地策略回测',skills:'技能库',watch:'我的自选',library:'研报历史'}[p];if(innerWidth<=1000)document.body.classList.remove('fold');if(p==='skills'){if(!skipSkill)skillPage()}else{const dest=p==='paper'?'#paper':p==='market'?'#market':p==='settings'?'#settings':p==='backtest'?'#backtest':p==='data'?'#data':p==='portfolio'?'#portfolio':p==='library'?'#library':p==='watch'?'#watch':'';if(location.hash!==dest)history.replaceState(null,'',location.pathname+dest)}if(p==='paper')paperPage();if(p==='market')openMarketBoard();if(p==='settings')settingsPage();if(p==='backtest')backtestPage();if(p==='data')dataPage();if(p==='portfolio')portfolioPage();if(p==='watch')renderWatch();if(p==='library')renderLibrary();if(p==='home')requestAnimationFrame(plot);window.scrollTo(0,0)}
function toggleWatch(code){const included=watch.some(x=>x.code===code);watch=watch.filter(x=>x.code!==code);if(!included&&stock?.code===code)watch.unshift({code,name:stock.name});save('watch',watch);meta();if(stock)star();if(page==='watch')renderWatch();toast(included?'已移出自选':'已加入我的自选')}
function renderWatch(){ $('#watch').innerHTML=`<section class="card"><div class="between"><h2>自选股票 <span class="pill">${watch.length}</span></h2><button class="secondary" data-page="home">查询股票</button></div><div class="list">${watch.map(x=>`<div class="watched"><button data-code="${esc(x.code)}"><span class="symbol">${esc(x.code)}</span><strong>${esc(x.name)}</strong>${icon('right')}</button><button class="link" data-unwatch="${esc(x.code)}">移出自选</button></div>`).join('')||`<div class="empty">${drawing}暂未添加自选股<p>点击股票名称旁的星标即可加入</p></div>`}</div></section>` }
function star(){const b=$('#star');if(!b)return;const yes=watch.some(x=>x.code===stock.code);b.classList.toggle('on',yes);b.title=yes?'移出自选':'加入自选';b.setAttribute('aria-label',b.title);b.setAttribute('aria-pressed',yes)}
const num=(x,unit='',d=2)=>x==null?'—':Number(x).toLocaleString('zh-CN',{minimumFractionDigits:d,maximumFractionDigits:d})+unit;
const color=x=>x>0?'positive':x<0?'negative':'';
const signed=(x,s='')=>(x>0?'+':'')+num(x,s);
function showStock(){let {name,code,market,quote:q,asof}=stock;let cap=q.market_cap;let date=q.asof||'';
 $('#stock').innerHTML=`<div class="between"><div class="ticker"><h2>${esc(name)}</h2><span class="symbol">${market} ${code}</span><button class="bare" id="star" data-action="star">${icon('star')}</button></div><div class="update" title="行情时间 ${esc(date)}">${stock.cached?'缓存':date?`<time>${date.slice(0,10)}</time> ${date.slice(11)}`:'暂无行情'}<button class="bare" title="刷新行情和年报" data-action="refresh" aria-label="刷新行情和年报">${icon('refresh')}</button></div></div>
 <div class="numbers"><div class="price ${color(q.change_pct)}">${num(q.price)}<div class="move">${q.change_pct?icon(q.change_pct>0?'up':'down'):''}${signed(q.change_amt)}　${signed(q.change_pct,'%')}</div></div>${[['总市值'+(cap>=10000?' (万亿)':' (亿)'),num(cap>=10000?cap/10000:cap)],['市盈率 PE',num(q.pe)],['市净率 PB',num(q.pb)]].map(a=>`<div class="metric"><small>${a[0]}</small><strong>${a[1]}</strong></div>`).join('')}</div>
 <div class="between chartTop"><h3>股价走势<span>前复权 · 元</span></h3><div class="tabs">${[1,3,6,12].map(n=>`<button data-range="${n}" class="${range===n?'active':''}">${n===12?'1年':n+'月'}</button>`).join('')}</div></div><div class="plot" id="plot"></div><div class="chartFoot"><span id="chartDate"></span><span>数据来源：腾讯行情</span></div>`;star();plot();fin()}
function plot(){const root=$('#plot');if(!root||!stock||!root.clientWidth)return;let a=stock.points;if(a.length<2){root.innerHTML='<div class="empty">暂无可用的日线数据</div>';return}
 const end=new Date(a.at(-1)[0]+'T00:00:00Z');end.setUTCMonth(end.getUTCMonth()-range);a=a.filter(r=>r[0]>=end.toISOString().slice(0,10));if(a.length<2){root.innerHTML='<div class="empty">此区间内日线数据不足</div>';$('#chartDate').textContent='';return}
 const w=root.clientWidth,h=root.clientHeight,prices=a.map(v=>v[1]),min=Math.min(...prices),max=Math.max(...prices),span=max-min||1;
 let step=span/4, scale=10**Math.floor(Math.log10(step));step=[1,1.25,1.5,2,2.5,3,4,5,6,8,10].map(x=>x*scale).find(n=>n>=step)||step;const low=Math.floor(min/step)*step,high=Math.ceil(max/step)*step||step,lines=Math.max(1,Math.round((high-low)/step));
 const left=high>999?48:41,right=w-12,top=12,bottom=h-26,dx=(right-left)/(a.length-1),X=i=>+(left+i*dx).toFixed(2),Y=v=>+(bottom-(v-low)/(high-low||step)*(bottom-top)).toFixed(2);
 const d=a.map(([t,v],i)=>(i?'L':'M')+X(i)+' '+Y(v)).join(' '),nt=w<470?4:6;
 let axes='';for(let i=0;i<=lines;i++){let val=low+step*i;axes+=`<text x="2" y="${Y(val)+4}">${num(val,'',step%1?step<.01?3:2:0)}</text><path d="M${left} ${Y(val)}H${right}" stroke="#e2e8f1" stroke-dasharray="4 4"/>`}
 for(let i=0;i<nt;i++){let j=Math.round(i*(a.length-1)/(nt-1));axes+=`<text x="${X(j)}" y="${h-4}" text-anchor="${i==0?'start':i==nt-1?'end':'middle'}">${a[j][0].slice(5)}</text>`}
 root.innerHTML=`<svg role="img" aria-label="${esc(stock.name)}最近${range}个月前复权走势" viewBox="0 0 ${w} ${h}"><defs><linearGradient id="area" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#3781ff" stop-opacity=".23"/><stop offset="1" stop-color="#4385ff" stop-opacity=".015"/></linearGradient></defs><g font-size="11" fill="#8998ad">${axes}</g><path d="${d} L${right} ${bottom} L${left} ${bottom}Z" fill="url(#area)"/><path d="${d}" fill="none" stroke="#2d6bf6" stroke-width="2.3" stroke-linejoin="round" stroke-linecap="round"/><circle cx="${right}" cy="${Y(prices.at(-1))}" r="6" fill="#286bff29"/><circle cx="${right}" cy="${Y(prices.at(-1))}" r="3.6" fill="#286bff" stroke="white" stroke-width="1.4"/><g id="cross"></g></svg><div hidden class="tip"></div>`;
 $('#chartDate').textContent=a[0][0]+' 至 '+a.at(-1)[0];const tip=root.querySelector('.tip');root.onpointermove=e=>{const i=Math.max(0,Math.min(a.length-1,Math.round((e.clientX-root.getBoundingClientRect().left-left)/dx))),x=X(i),y=Y(prices[i]);$('#cross').innerHTML=`<path d="M${x} ${top}V${bottom}" stroke="#85abff" stroke-dasharray="4 4"/><circle cx="${x}" cy="${y}" r="4.5" fill="#286bff" stroke="white" stroke-width="1.8"/>`;tip.innerHTML=`${a[i][0]}<b>¥ ${num(prices[i])}</b>`;tip.hidden=false;tip.style.left=Math.max(0,Math.min(w-tip.offsetWidth,x+13))+'px';tip.style.top=(y>56?y-47:y+16)+'px'};root.onpointerleave=()=>{tip.hidden=true;if($('#cross'))$('#cross').innerHTML=''};
}
new ResizeObserver(()=>plot()).observe($('.stock'));
function fin(){const rows=stock.rows.slice(0,5),fields=[['营业总收入','revenue'],['归母净利润','profit'],['经营现金流净额','ocf'],['自由现金流估算','fcf'],['加权 ROE','roe','%'],['销售毛利率','gross','%'],['销售净利率','net','%'],['资产负债率','debt','%']];
 const table=tab==='data'?`<tr><th>指标（亿元）</th>${rows.map(r=>`<th>${r.year} 年</th>`).join('')}</tr>${fields.map(([title,k,u])=>`<tr><td>${title}</td>${rows.map(r=>`<td>${num(r[k],u)}</td>`).join('')}</tr>`).join('')}`:`<tr><th>筛选指标</th><th>实际值</th><th>参考阈值</th><th>初筛</th></tr>${stock.checks.map(r=>`<tr><td>${esc(r.name)}</td><td>${esc(r.value)}</td><td>${esc(r.threshold)}</td><td class="${r.state==='关注'?'positive':r.state==='达标'?'negative':''}">${r.state}</td></tr>`).join('')}`;
 $('#fin').innerHTML=`<div class="between"><h2>${icon('finance')}财务摘要</h2><div class="tabs"><button data-tab="data" class="${tab==='data'?'active':''}">历年财务</button><button data-tab="checks" class="${tab==='checks'?'active':''}">质量筛选</button></div></div>${rows.length?`<div class="datawrap"><table>${table}</table></div><div class="tableNote">${tab==='checks'?'未判断豁免条件，股本增幅未剔除并购或送转。':'金额单位：人民币亿元，比例除外。缺失数据以 — 表示。'} 来源：${esc(stock.annualSource||'东方财富')} · 年报</div>`:'<div class="empty">暂无年报，点击股票右侧刷新重试。</div>'}`}
function config(){
 $('#modes').innerHTML=Object.entries(info).map(([k,[name,desc]])=>`<button class="mode ${k===mode?'active':''}" data-mode="${k}" aria-pressed="${k===mode}"><span class="micon ${k}">${icon(k)}</span><span><strong>${name}</strong><small>${desc}</small></span><span class="radio"></span></button>`).join('');
 $$('[data-engine]').forEach(b=>{let on=b.dataset.engine===engine;b.classList.toggle('active',on);b.setAttribute('aria-pressed',on)});
 $('#explain').textContent=engine==='local'?'基于财务规则计算，不调用付费接口':canAI?'仅发送匿名指标，预览确认后按量付费':'未找到 DeepSeek 助手，请选择本地分析';
 $('#generate').disabled=busy||loading||!stock?.rows.length||(engine==='deepseek'&&!canAI);$('#generate').innerHTML=icon('spark')+(busy?'处理中…':engine==='local'?'生成研究报告':'预览 DeepSeek 请求');
}
async function load(code,force=false){const id=++requestId;goPage('home');warn('');loading=true;config();$('#go').textContent='查询中';$('#matches').hidden=true;$('#query').value='';$('#stock').innerHTML='<div class="waiting">正在获取 '+esc(code)+' 行情和年报…</div>';$('#fin').innerHTML='';try{const s=await api('stock?code='+encodeURIComponent(code)+(force?'&force=1':''));if(requestId!==id)return;stock=s;recent=[{code:s.code,name:s.name},...recent.filter(r=>r.code!==code)].slice(0,5);save('recent',recent);meta();showStock();warn(s.cached?'暂时无法联网，显示本地缓存：'+s.fetched:s.annualCached?'年报源暂不可用，使用缓存：'+s.annualCached:!s.rows.length?'未取得年报，暂时无法生成研究报告。':!s.quote.asof?'未取得行情，以下仅展示可用数据。':'')}
 catch(e){if(requestId!==id)return;stock=null;$('#stock').innerHTML=`<div class="waiting">${drawing}查询失败，请核对代码或网络<button class="secondary" data-code="${esc(code)}">重试</button></div>`;warn(e.message)}finally{if(id===requestId){loading=false;$('#go').textContent='查询';config()}}}
$('#search').onsubmit=async e=>{e.preventDefault();let text=$('#query').value.trim();if(!text){$('#query').focus();return toast('请输入股票代码或公司简称')}if(/^\d{6}$/.test(text))return load(text);$('#matches').hidden=true;warn('');try{const a=await api('find?q='+encodeURIComponent(text));if(text!==$('#query').value.trim())return;if(!a.length)return warn('未匹配到沪深 A 股，请尝试输入六位股票代码。');if(a.length===1)return load(a[0].code);$('#matches').innerHTML=a.map(r=>`<button type="button" data-code="${esc(r.code)}">${esc(r.name)}<small>${esc(r.code)}</small></button>`).join('');$('#matches').hidden=false}catch(e){warn(e.message)}};
$('#query').oninput=()=>$('#matches').hidden=true;
function reviewMarkup(v){
 if(!v||v.error)return '<small class="reviewFallback">本地复核暂不可用，仍可查看原报告</small>';
 const matched=v.rows.filter(x=>x.status==='match').length;
 const diff=v.rows.filter(x=>x.status==='diff').length;
 const pending=v.rows.length-matched-diff;
 const count=v.levels.filter(x=>x.valid).length;
 const price=n=>'¥'+Number(n).toFixed(2);
 const chip=(label,color='')=>'<span class="rvChip '+color+'">'+esc(label)+'</span>';
 const process=v.stages.map(x=>chip(x,v.deep&&/已完成|成功|4\/4/.test(x)?'rvOk':'rvPlain')).join('');
 const amount=v.cost!=null?'<span class="rvCost">估费 '+price(v.cost)+'</span>':'';
 const flags=[v.rows.length?chip('数值一致 '+matched+'/'+v.rows.length,pending||diff?'rvPlain':'rvOk'):chip('数值待核','rvWarn')];
 if(diff)flags.push(chip(diff+' 项有差异','rvBad'));
 if(pending)flags.push(chip(pending+' 项缺对照','rvWarn'));
 if(v.levels.length){
  const observed=v.levels.some(x=>x.text==='仅观察条件');
  flags.push(chip(count?'原文区间 '+count+'/3':observed?'原文仅有观察区间':'原文无明确区间',count===3?'rvPlain':'rvWarn'));
 }
 if(v.original==='抽检打回')flags.push(chip('原抽检打回','rvBad'));
 const reasons=v.notes.map(n=>'<li>'+esc(n)+'</li>').join('');
 const origin=x=>({'估值附件':'估值附件（东方财富）','行情附件':'行情附件（腾讯）'})[x.origin]||x.origin;
 const item=x=>'<div class="rvRecord"><div><b>'+esc(x.label)+'</b><small>'+esc(x.day)+' · '+esc(origin(x))+'</small></div>'+
   '<div>报告 '+esc(x.value)+' '+esc(x.unit)+'<small>'+esc(x.source)+(x.actual!==''?'　'+esc(x.actual)+' '+esc(x.unit):'　暂无对照')+'</small>'+
   (x.note?'<small>'+esc(x.note)+'</small>':'')+'</div>'+
   (x.status==='diff'?chip('有差异','rvBad'):x.status==='pending'?chip('待核','rvWarn'):chip('一致','rvOk'))+'</div>';
 const usage=v.deep?'<p>公开搜索 '+Number(v.searches||0)+' 次 · '+esc(v.filing||'公告来源见正文')+
   (v.cost!=null?' · 估费 '+esc(v.cost)+' 元'+(v.budget?' / 预算 '+esc(v.budget)+' 元':''):'')+
   (v.uncertain?' · 含 '+Number(v.uncertain)+' 笔费用预留':'')+'</p>':'';
 return '<details class="rvBox"><summary><span class="rvStages">'+process+amount+'</span><span class="rvFlags">'+flags.join('')+
   '<span class="rvToggle">'+(v.notes.length?'待复核 '+v.notes.length+' 项 · ':'')+'核验明细</span></span></summary>'+
   '<section class="rvDetails">'+(reasons?'<h4>待复核事项</h4><ul>'+reasons+'</ul>':'')+
   (v.levels.length?'<h4>原报告的三档策略</h4><div class="rvLevels">'+v.levels.map(x=>'<span>'+esc(x.name)+'　<b>'+esc(x.text)+'</b></span>').join('')+'</div><p>只统计价格栏明确列出的区间，条件观察区另列。参考区间不代表买入建议，触发条件见原文。</p>':'')+
   '<h4>本地数值核对</h4><p>'+esc(v.scope)+' 按报告显示精度比对，保留舍入误差。相同底层公告可能由多个平台转录。</p>'+
   v.rows.map(item).join('')+usage+'<p class="rvTime">复核时间 '+esc(v.checked)+(v.original?'　生成时状态 · '+esc(v.original):'')+'</p></section></details>';
}
async function loadReviews(container,report=null){
 const targets=[...container.querySelectorAll('[data-review]')];
 if(!targets.length)return;
 let data={};
 try{data=await api('reviews?ids='+encodeURIComponent(targets.map(el=>el.dataset.review).join(',')))}catch{}
 for(const el of targets){
  if(!el.isConnected)continue;
  el.innerHTML=reviewMarkup(data[el.dataset.review]);
  const code=data[el.dataset.review]?.valuationCode||(report?.skill==='investment-team'?tierCode(report):'');
  if(code)el.dataset.valueCode=code;
 }
 const slots=targets.filter(el=>el.isConnected&&el.dataset.valueCode);
 if(!slots.length)return;
 const codes=[...new Set(slots.map(el=>el.dataset.valueCode))];
 let valuations={};
 try{valuations=await api('valuations?codes='+encodeURIComponent(codes.join(',')))}catch{}
 for(const el of slots){
  if(!el.isConnected)continue;
  const code=el.dataset.valueCode;
  const v=valuations[code]||{code,zone:'暂缺估值',warnings:['未读取到本地数据，请检查本地数据中心后刷新。']};
  el.insertAdjacentHTML('beforeend',Valuation.card(v,report?'reader':'library'));
  if(report){
   report.valuationNote=Valuation.plain(v);
   if(v.price>0&&v.asof?.slice(0,10)>=tierSession()&&v.code===tierCode(report))return v;
  }
 }
}
function reviewSlot(id){
 return '<div class="rvSlot" data-review="'+esc(id)+'"><small>正在核对本地数据…</small></div>';
}
function reportOptions(r){
 if(r.quality)return `<small class="reportOptions ${r.quality.startsWith('流程完成')?'':'offline'}">生成时核验 · ${esc(r.quality)}</small>`;
 if(r.engine!=='Codex')return '';
 const labels=[];
 if(typeof r.web==='boolean')labels.push(r.web?'已允许联网':'未开启联网');
 if(typeof r.attach==='boolean')labels.push(r.attach?'已勾选附加数据':'未勾选附加数据');
 return labels.length?`<small class="reportOptions ${r.web===false?'offline':''}">${labels.join(' · ')}</small>`:'';
}
// A running older local service has no option flags in /history. Read only visible
// Codex reports in that case and keep just their two flags, never the report bodies.
async function loadLegacyOptions(r){
 if(r.engine!=='Codex'||'web' in r)return;
 try{
  const {web,attach}=await api('report?id='+encodeURIComponent(r.id));
  Object.assign(r,{web,attach});
  const link=[...document.querySelectorAll('#all .historyItem [data-report-id]')].find(b=>b.dataset.reportId===r.id)?.previousElementSibling;
  const target=link?.querySelector('.historyText');
  if(target && !target.querySelector('.reportOptions'))target.insertAdjacentHTML('beforeend',reportOptions(r));
  if(dialog.open && $('#modalFoot [data-action="remove"]')?.dataset.reportId===r.id && !$('#modalBody .reportOptions'))
   $('#modalBody p').insertAdjacentHTML('beforeend',reportOptions(r));
 }catch{} // Missing metadata should not prevent opening a report.
}
function row(r,full=false){
 if(full)loadLegacyOptions(r);
 const link=`<a class="reportRow" href="${reportUrl(r.id)}"><span class="micon">${icon('file')}</span><span class="historyText"><strong>${esc(r.name)} · ${esc(r.mode)}</strong><small>${full?esc(r.code)+'　':''}${esc(full?r.created:r.created.slice(5,16))}　${esc(r.engine)}</small></span>${icon('right')}</a>`;
 return full?`<div class="historyItem">${link}<button type="button" class="danger" data-action="delete" data-report-id="${esc(r.id)}" aria-label="删除 ${esc(r.name)} ${esc(r.created)} 的研报">删除</button>${reviewSlot(r.id)}</div>`:link;
}
function historySummary(){meta();$('#last').innerHTML=historyRows.slice(0,3).map(r=>row(r)).join('')||`<div class="empty">${drawing}暂无研报<p>生成后会自动保存在这里</p></div>`;}
async function historyLoad(){historyRows=await api('history');historySummary();if(page==='library')renderLibrary()}
function confirmReportDeletion(r){
 if(!r)return toast('找不到这份研报，请刷新列表。');
 modal('删除研报',`<p><strong>${esc(r.name)} · ${esc(r.mode)}</strong><br>${esc(r.code)}　${esc(r.created)}　${esc(r.engine)}${reportOptions(r)}</p><p>只删除这一份本地研报，其他版本不受影响。删除后无法恢复。</p>`,
 `<button class="secondary" data-action="close">取消</button><button class="danger" data-action="remove" data-report-id="${esc(r.id)}">确认删除</button>`);
}
async function removeReport(button){
 const id=button.dataset.reportId;
 if(!id || button.disabled)return;
 button.disabled=true;
 await api('remove',{id});
 if(dialog.contains(button))dialog.close();
 try{localStorage.removeItem('brk:reader:'+id)}catch{}
 if(opened?.id===id){readingDeleted=true;location.replace('/#library');return}
 historyRows=historyRows.filter(r=>r.id!==id);
 historySummary();
 if(page==='library'){$('#library .pill').textContent=historyRows.length;renderRows()}
 toast('已删除这份研报');
}
function renderLibrary(){pageNo=0;$('#library').innerHTML=`<div class="card"><div class="between"><h2>全部研报 <span class="pill">${historyRows.length}</span></h2><input class="listSearch" placeholder="搜索公司、代码或模式" aria-label="搜索历史研报" id="filter"></div><div id="all" class="list"></div></div>`;$('#filter').oninput=()=>{pageNo=0;renderRows()};renderRows()}
function renderRows(){const q=$('#filter').value.trim().toLowerCase(),list=historyRows.filter(r=>[r.name,r.code,r.mode,r.engine,r.created].join(' ').toLowerCase().includes(q));
 pageNo=Math.max(0,Math.min(pageNo,Math.ceil(list.length/10)-1));
 $('#all').innerHTML=list.slice(pageNo*10,pageNo*10+10).map(r=>row(r,true)).join('')||`<div class="empty">${drawing}${q?'没有匹配的研报':'暂无研报'}<button class="link" data-page="home">返回工作台</button></div>`;if(list.length>10)$('#all').innerHTML+=`<div class="pages"><button class="secondary" data-step="-1" ${pageNo?'':'disabled'}>上一页</button>${pageNo+1} / ${Math.ceil(list.length/10)}<button class="secondary" data-step="1" ${(pageNo+1)*10>=list.length?'disabled':''}>下一页</button></div>`;loadReviews($('#all'))}
function modal(title,body,buttons=''){ $('#dialogTitle').textContent=title;$('#modalBody').innerHTML=body;$('#modalFoot').innerHTML=buttons||'<button class="primary" data-action="close">知道了</button>';if(!dialog.open)dialog.showModal();$('#modalBody').scrollTop=0 }
function reportUrl(id){return '/?report='+encodeURIComponent(id)}
function report(r){if(dialog.open)dialog.close();location.assign(reportUrl(r.id))}
function download(){let r=opened;if(r.skill)return skillDownload(r);let text=`${r.name}（${r.market} ${r.code}）· ${r.mode}\n${r.created}  |  ${r.engine}  |  年报截至 ${r.year} 年\n数据快照：${r.fetched}${r.cached?'（缓存）':''}${r.annualCached?' · 年报缓存 '+r.annualCached:''}\n\n`+r.parts.map(a=>a.join('\n')).join('\n\n')+`\n\n来源：腾讯行情、${r.annualSource||'东方财富'}年报数据。\n${r.usage?r.usage.model+' · '+r.usage.total_tokens+' tokens\n':''}仅供研究，不构成投资建议。`;
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob(['\ufeff',text],{type:'text/plain;charset=utf-8'}));a.download=`${r.code}-${r.name}-${r.mode}-${r.created.replace(/[-: ]/g,'')}.txt`;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000)}
async function generate(confirm=false){if(busy)return;busy=true;config();const s=stock,m=mode;try{
 if(confirm){modal('DeepSeek 分析中','正在请求模型，请勿重复提交。关闭对话框不会取消请求，完成后可在研报历史中查看。','<button class="secondary" data-action="close">收起</button>')}
 const r=await api(confirm?'confirm':'generate',confirm?{ticket}:{code:s.code,mode:m,engine,fetched:s.fetched,cached:!!s.cached});
 if(r.ticket){ticket=r.ticket;let p=r.preview;modal('确认 DeepSeek 请求',`<div class="notice">${esc(s.name)} · ${info[m][0]}。将发送以下匿名财务摘要至 DeepSeek 官方接口。按量计费，输出上限 ${p.max_tokens} tokens，不自动重试。</div><p>模型：${esc(p.model)}　·　预览有效期 5 分钟</p>${p.messages.map(msg=>`<h3>${msg.role==='system'?'系统提示':'分析内容'}</h3><pre>${esc(msg.content)}</pre>`).join('')}<p class="subtle">未发送股票名称、代码、原始行情、文件、持仓或账户资料。请仅在有权分享上述汇总数据时确认。模型返回仅作待核验意见。</p>`,`<button class="secondary" data-action="close">取消</button><button class="primary" data-action="confirm">确认付费调用一次</button>`);return}
 if(!confirm||dialog.open)return report(r);toast('研报已生成，可在历史中查看');await historyLoad()
 }catch(e){modal('未完成分析',`<p>${esc(e.message)}</p>`)}finally{busy=false;config()}}
function help(){modal('使用与数据说明',`<h3>开始研究</h3><p>输入沪深 A 股代码或公司简称，按回车查询。点击星标加入自选，使用图表上方的时间按钮切换区间，在曲线上移动可查看当日价格。</p><h3>三种报告</h3><p>综合速览汇总经营表现与行情估值；财报解读对比最近五份可用年度报表；质量筛选参考 AI Berkshire 的七项去劣规则，最长需要连续十年数据。首页是精简流程；进入左侧「技能库」可使用 24 项专用工作流。本地底稿不调用模型，DeepSeek 仅处理单独填写的脱敏摘要，Codex 按原版技能生成正文，多角色采用同一模型分视角审阅。</p><h3>分析与隐私</h3><p>默认本地生成。历史财报和估值优先读取理杏仁本地库，缺失时在线补充。最新行情和交叉核验继续联网。选择 DeepSeek 后先展示实际请求，确认才使用预览指定的付费接口。模型可能有误，需人工复核。</p><h3>口径与局限</h3><p>日线来自腾讯前复权行情，涨跌相对昨收，红涨绿跌。PE、PB 采用接口口径。年报优先取自理杏仁本地库，数据来源及截止日期见各项材料，未独立审计。自由现金流按经营现金流净额减购建长期资产现金支出估算。财务金额为人民币亿元，阈值按未舍入值判断。金融企业及特殊行业不宜直接套用筛选条件。</p><h3>本地储存</h3><p>当前查询缓存 90 秒，点击刷新可重新获取。研报保存在本机工作目录的 workspace.sqlite3，可导出为文本。自选和最近查看保存在当前浏览器。要在另一窗口继续，访问 ${esc(location.origin)}。</p><h3>查询日期</h3><p>当前快照：${esc(stock?.fetched||'尚未查询')}。行情与年报时间各自独立，请以原始披露为准。</p>`)}
$('#menu').onclick=()=>document.body.classList.toggle('fold');$('#shade').onclick=()=>document.body.classList.remove('fold');
document.addEventListener('click',async e=>{if(!e.target.closest('#search'))$('#matches').hidden=true;let b=e.target.closest('button');if(!b||b.disabled)return;let d=b.dataset;
 try{
 if(d.code)return await load(d.code);if(d.page){if(d.page==='home'&&!stock&&!loading)return load(recent[0]?.code||'600519');if(d.page==='skills')history.replaceState(null,'','#skills');goPage(d.page);if(d.page==='library')await historyLoad();return}
 if(d.range){range=+d.range;$$('[data-range]').forEach(b=>b.classList.toggle('active',+b.dataset.range===range));plot()}
 if(d.mode){mode=d.mode;config();if(stock&&!loading){tab=mode==='quality'?'checks':'data';fin()}}
 if(d.engine){engine=d.engine;config()}if(d.tab){tab=d.tab;fin()}if(d.unwatch)toggleWatch(d.unwatch);if(d.step){pageNo+=Number(d.step);renderRows()}
 if(b.id==='generate')return await generate();
 switch(d.action){case 'star':toggleWatch(stock.code);break;case 'refresh':await load(stock.code,true);break;case 'help':help();break;case 'close':dialog.close();break;case 'confirm':await generate(true);break;case 'export':download();break;
 case 'delete':confirmReportDeletion(d.reportId?historyRows.find(r=>r.id===d.reportId):opened);break;
 case 'remove':await removeReport(b);break}
 }catch(e){if(dialog.open)modal('操作失败',esc(e.message));else toast(e.message)}});
$('#date').textContent=new Date().toLocaleDateString('zh-CN',{year:'numeric',month:'long',day:'numeric',weekday:'short'});
document.addEventListener('DOMContentLoaded',async()=>{const params=new URLSearchParams(location.search);if(params.has('report'))return initReader(params.get('report'));config();try{const init=await api('init');key=init.key;canAI=init.ds;$('#health').textContent='本地服务在线';$('#health').classList.add('ok');if(params.has('reuse')){
 const r=await api('report?id='+encodeURIComponent(params.get('reuse')));await historyLoad();history.replaceState(null,'','/#skills/'+r.skill);goPage('skills',true);await skillPage();if(page==='skills'&&skillBy(r.skill))openSkill(skillBy(r.skill),r.values,r.attach)
 }else if(location.hash.startsWith('#skills')){await historyLoad();goPage('skills')}
 else if(location.hash==='#market'){goPage('market');await historyLoad()}
 else if(location.hash==='#settings'){goPage('settings');await historyLoad()}
 else if(location.hash==='#paper'){goPage('paper');await historyLoad()}
 else if(location.hash==='#backtest'){goPage('backtest');await historyLoad()}
 else if(location.hash==='#data'){await historyLoad();goPage('data')}
 else if(location.hash==='#portfolio'){goPage('portfolio');await historyLoad()}
 else if(location.hash==='#library'||location.hash==='#watch'){await historyLoad();goPage(location.hash.slice(1));restoreList()}
 else await Promise.all([historyLoad(),load(recent[0]?.code||'600519')]);checkJobs()}catch(e){$('#health').textContent='连接异常';warn(e.message)}});

// Standalone report documents: native links, browser navigation, and page scrolling.
let readingDeleted=false;
function restoreList(){
 const saved=history.state?.list;if(!saved||page!=='library')return;
 $('#filter').value=saved.query;pageNo=saved.index;renderRows();if(!$('#all .reportRow')&&pageNo){pageNo=0;renderRows()}
 requestAnimationFrame(()=>window.scrollTo(0,saved.y));
}
window.addEventListener('pagehide',()=>{
 if(page==='library'&&$('#filter'))history.replaceState({list:{index:pageNo,query:$('#filter').value,y:scrollY}},'',location.href);
});
window.addEventListener('pageshow',async e=>{
 if(!e.persisted||page==='reader')return;
 try{await historyLoad();restoreList();checkJobs()}catch{toast('请刷新以更新研报列表')}
});
function readerInline(text){
 // Escape all model/user text. Only absolute HTTP(S) sources are clickable.
 const mark=t=>esc(t).replace(/\*\*([^*\n]+?)\*\*/g,'<strong>$1</strong>').replace(/`([^`\n]+)`/g,'<code>$1</code>');
 const re=/\[([^\]\n]{1,400})\]\((https?:\/\/[^\s<>"()]+(?:\([^\s<>()]*\)[^\s<>()]*)*)\)/gi;
 let str='',last=0;
 for(const m of text.matchAll(re)){
  str+=mark(text.slice(last,m.index));last=m.index+m[0].length;
  try{const u=new URL(m[2]);if(!['https:','http:'].includes(u.protocol)||u.username||u.password)throw Error();
   str+=`<a href="${esc(u.href)}" target="_blank" rel="noopener noreferrer" title="${esc(u.hostname)}">${mark(m[1])}</a>`;
  }catch{str+=mark(m[0])}
 }
 return str+mark(text.slice(last));
}
// Attach a dated price comparison at read time. Saved research and source tables stay intact.
const tierNames=['激进型','稳健型','保守型'];
function tierCode(r){
 const codes=s=>[...new Set([...String(s??'').matchAll(/(?<!\d)(?:60[0135]|68[89]|00[0123]|30[01])\d{3}(?!\d)/g)].map(m=>m[0]))];
 const subject=r.values?.subject||r.name||'';
 const direct=codes(subject),saved=codes(r.code);
 if(direct.length>1||saved.length>1||direct.length&&saved.length&&direct[0]!==saved[0])return '';
 if(direct.length||saved.length)return direct[0]||saved[0];
 // Older reports without attached data can still have the ticker in the main heading.
 const heading=String(r.parts[0]?.[1]||'').match(/^#\s+(.+)$/m)?.[1]||'';
 const inTitle=codes(heading);
 return subject.trim()&&heading.includes(subject.trim())&&inTitle.length===1?inTitle[0]:'';
}
function tierRange(text){
 const clean=text.replace(/[*\x60\s]/g,'').normalize('NFKC');
 if(/港元|港币|美元|美金|HKD|USD|ADS|ADR|\$|H股/i.test(clean))return null;
 const m=clean.match(/^(?:人民币|CNY|¥)?(\d{1,6}(?:\.\d{1,4})?)(?:元(?:\/股)?)?(?:[-~–—−至到])(?:人民币|CNY|¥)?(\d{1,6}(?:\.\d{1,4})?)(?:元(?:\/股)?|人民币|CNY)?(?=$|[（(，,;；【\[])/i);
 if(!m)return null;
 const units=s=>{const [n,f='']=s.split('.');return Number(n)*10000+Number(f.padEnd(4,'0'))};
 const lo=units(m[1]),hi=units(m[2]);
 return lo>0&&lo<=hi?{lo,hi}:null;
}
function tierCompare(rows,q){
 const price=v=>(v/10000).toFixed(v%100===0?2:4).replace(/(\.\d{2})0+$/,'$1');
 const bands=rows.map(({name,range})=>({name,...tierRange(range)})).filter(x=>x.lo);
 const result={hits:[],title:'暂无法判定',detail:'',quote:''};
 if(!bands.length){result.detail='报告未提供可核对的人民币每股价格区间。';return result}
 if(!q){result.detail='暂无可核对的股价或证券代码。';return result}
 const value=Math.round(q.price*10000);
 result.quote=q.code+' · '+q.asof+' · '+q.source;
 result.price=price(value)+' 元';
 result.hits=bands.filter(b=>b.lo<=value&&value<=b.hi).map(b=>b.name);
 const missing=tierNames.filter(name=>!bands.some(b=>b.name===name));
 const high=Math.max(...bands.map(b=>b.hi)),low=Math.min(...bands.map(b=>b.lo));
 if(result.hits.length){
  result.title='落在'+result.hits.join('、')+'区间';
  if(result.hits.length>1)result.detail='按含端点区间，同时落入多档。';
 }else if(value>high||value<low){
  const above=value>high,edge=above?high:low;
  result.title=(above?'高于':'低于')+(missing.length?'已给出的':'全部')+'价格区间';
  result.detail=(above?'比最高价 ':'比最低价 ')+price(edge)+(above?' 元高 ':' 元低 ')+price(Math.abs(value-edge))+' 元。';
 }else{
  result.title='位于已给区间之间';
  result.detail='未落入任何已给出的价格区间。';
 }
 if(missing.length)result.detail+=missing.join('、')+'无可核对区间。';
 result.detail+='仅比较价格，其他触发条件仍需核实。';
 return result;
}
function tierSession(now=Date.now()){
 const bj=new Date(now+8*3600000);
 if(bj.getUTCHours()*60+bj.getUTCMinutes()<570)bj.setUTCDate(bj.getUTCDate()-1);
 while([0,6].includes(bj.getUTCDay()))bj.setUTCDate(bj.getUTCDate()-1);
 return bj.toISOString().slice(0,10);
}
async function tierQuote(code){
 if(!code)return null;
 const expected=tierSession();
 let local;
 try{
  const row=(await api('data/query?kind=candlestick&code='+code)).rows[0];
  if(row?.code===code&&(!row.data.stockCode||row.data.stockCode===code)&&Number.isFinite(row.data.close)&&row.data.close>0&&/^\d{4}-\d{2}-\d{2}$/.test(row.day)){
   local={code,price:row.data.close,asof:row.day,source:'理杏仁 · 本地收盘价'};
   if(row.day>=expected)return local;
  }
 }catch{}
 try{
  const stock=await api('stock?code='+code),q=stock.quote;
  if(stock.code===code&&Number.isFinite(q?.price)&&q.price>0&&/^\d{4}-\d{2}-\d{2} /.test(q.asof)&&(!local||q.asof.slice(0,10)>local.asof))
   return {code,price:q.price,asof:q.asof,source:'腾讯行情'+(stock.cached?' · 缓存':''),stale:q.asof.slice(0,10)<expected||!!stock.cached};
 }catch{}
 return local?{...local,stale:true}:null;
}
async function markTiers(r,root,valuation=null){
 const panel=root.querySelector('.tierPosition');
 if(!panel)return;
 const table=panel.nextElementSibling;
 const rows=[...table.querySelectorAll('tbody tr')].map(tr=>({
  tr,name:tr.cells[0].textContent.trim(),range:tr.cells[Number(panel.dataset.priceColumn)].textContent
 }));
 const q=rows.some(row=>tierRange(row.range))?(valuation||await tierQuote(tierCode(r))):null;
 const result=tierCompare(rows,q);
 const label=q?.stale?'历史参考价':q?.source.includes('收盘')?'最近收盘价':'当前股价';
 const prefix=result.price?label+' '+result.price:'股价档位';
 const subtitle=(q?.stale?'未取得更新行情，以下仅按历史价格比较。':'')+result.detail;
 r.tierNote=[prefix+' · '+result.title,result.quote,subtitle].filter(Boolean).join('\n');
 panel.innerHTML='<div><span>'+esc(prefix)+'</span><strong>'+esc(result.title)+'</strong></div>'+
  (result.quote?'<small>'+esc(result.quote)+'</small>':'')+'<small>'+esc(subtitle)+'</small>';
 for(const {tr,name} of rows){
  if(!result.hits.includes(name))continue;
  tr.classList.add('tierHit');
  const badge=document.createElement('span');
  badge.className='tierBadge';badge.textContent=q.stale?'历史价所在档':'现价所在档';
  tr.cells[0].append(badge);
 }
}
function renderArticle(r){
 const toc=[],blocks=[];let title='',marked=false;
 const heading=(text,rank=2)=>{
  const name=text.replace(/\*\*|`/g,'').trim();if(!name)return;
  const id=rank===2?'chapter-'+(toc.length+1):'';
  if(id)toc.push({id,name});
  blocks.push(`<h${rank}${id?` id="${id}"`:''}>${readerInline(text)}</h${rank}>`);
 };
 const cells=line=>line.trim().replace(/^>\s?/,'').replace(/^[|｜]/,'').replace(/[|｜]$/,'').split(/(?<!\\)[|｜]/).map(v=>v.trim().replace(/\\\|/g,'|'));
 function textPart(label,raw,index){
  const lines=String(raw).replace(/\r\n?/g,'\n').split('\n');
  const structured=lines.some(x=>/^#{1,2}\s/.test(x));
  const numbered=lines.some(x=>/^#{1,2}\s+[一二三四五六七八九十百]+[、.．]/.test(x));
  const titleIndex=lines.findIndex(x=>/^#\s+/.test(x)&&!/^#\s+[一二三四五六七八九十百]+[、.．]/.test(x));
  if(index===0&&titleIndex>=0&&titleIndex<18&&structured){title=lines[titleIndex].replace(/^#\s+|\*\*|`/g,'').trim();lines[titleIndex]=''}
  const strategies=/^\s*\|?\s*\**(策略|类型)\**\s*\|/.test(raw);
  if(strategies)heading('三档策略');else if(!structured||index>0||!title)heading(label);
  let para=[];
  const flush=()=>{if(para.length){blocks.push('<p>'+para.map(readerInline).join('<br>')+'</p>');para=[]}};
  for(let i=0;i<lines.length;){
   const line=lines[i].trim();
   if(!line){flush();i++;continue}
   if(/^```/.test(line)){flush();let code=[];i++;while(i<lines.length&&!/^```/.test(lines[i]))code.push(lines[i++]);i++;blocks.push(`<pre>${esc(code.join('\n'))}</pre>`);continue}
   const h=line.match(/^(#{1,6})\s+(.+)/);
   if(h){flush();const rank=h[1].length;const top=rank===1||(rank===2&&(!numbered||/^[一二三四五六七八九十百]+[、.．]/.test(h[2])));heading(h[2],top?2:rank===2||!numbered||/^\d+\.\d+/.test(h[2])?3:4);i++;continue}
   if(/^(?:---+|\*\*\*+|___+)$/.test(line)){flush();i++;continue}
   if(/[|｜]/.test(line)&&i+1<lines.length){
    const headers=cells(line),sep=cells(lines[i+1]);
    if(headers.length>=2&&headers.length===sep.length&&sep.every(x=>/^:?-{2,}:?$/.test(x))){
     flush();const align=sep.map(x=>x.endsWith(':')?(x.startsWith(':')?'center':'right'):'left');
     const tr=(a,tag)=>'<tr>'+a.map((v,j)=>`<${tag} data-label="${esc((headers[j]||'').replace(/\*\*/g,''))}" style="text-align:${align[j]||'left'}">${readerInline(v)}</${tag}>`).join('')+'</tr>';
     i+=2;let rows=[],names=[];
     while(i<lines.length&&/[|｜]/.test(lines[i])){const a=cells(lines[i]);if(a.length!==headers.length)break;rows.push(tr(a,'td'));names.push(a[0].replace(/\*\*|`/g,'').trim());i++}
     const column=headers.findIndex(c=>/价格区间|股价区间|价位区间|价格范围/.test(c));
     const strat=/策略|类型/.test(headers[0])&&headers.some(c=>c.includes('价格')||c===headers[column]);
     if(!marked&&r.skill==='investment-team'&&strat&&column>0&&tierNames.every(n=>names.includes(n))){
      marked=true;
      blocks.push(`<div class="tierPosition" role="status" data-price-column="${column}">正在核对股价与三档区间…</div>`);
     }
     blocks.push(`<div tabindex="0" role="region" aria-label="${esc(headers.join('，'))}" class="readingTable${strat?' strategies':''}"><table><thead>${tr(headers,'th')}</thead><tbody>${rows.join('')}</tbody></table></div>`);continue;
    }
   }
   const list=line.match(/^([-*+]|\d+\.)\s+(.+)/);
   if(list){flush();const ordered=list[1].endsWith('.'),tag=ordered?'ol':'ul';let items=[];
    while(i<lines.length){const item=lines[i].trim().match(/^([-*+]|\d+\.)\s+(.+)/);if(!item||item[1].endsWith('.')!==ordered)break;
     items.push(`<li${ordered?` value="${parseInt(item[1],10)}"`:''}>${readerInline(item[2])}</li>`);i++}
    blocks.push(`<${tag}>${items.join('')}</${tag}>`);continue}
   if(line.startsWith('>')){flush();blocks.push('<blockquote>'+readerInline(line.replace(/^>\s?/,''))+'</blockquote>');i++;continue}
   para.push(line);i++;
  }flush();
 }
 r.parts.forEach(([label,raw],i)=>textPart(label,raw,i));
 if(!marked&&r.skill==='investment-team'){
  r.tierNote='股价档位暂无法判定，未识别到完整的三档策略表。';
  blocks.unshift('<div class="tierPosition">'+esc(r.tierNote)+'</div>');
 }
 return {title:title||`${r.name} · ${r.mode}`,body:blocks.join(''),toc};
}
function readerMarkup(r){
 const {title,body,toc}=renderArticle(r);
 const jump=toc.map(({id,name})=>`<a href="#${id}" data-chapter="${id}">${esc(name)}</a>`).join('');
 const code=r.market&&r.code?esc(r.market+' '+r.code):'';
 const orig=!r.skill&&/^(SH|SZ)$/.test(r.market)&&/^\d{6}$/.test(r.code)?`<p>数据快照：${esc(r.fetched)}${r.cached?'（缓存）':''}${r.annualCached?' · 年报缓存 '+esc(r.annualCached):''}　<a target="_blank" rel="noopener noreferrer" href="https://gu.qq.com/${r.market.toLowerCase()}${r.code}">腾讯行情</a>　<a target="_blank" rel="noopener noreferrer" href="https://emweb.eastmoney.com/PC_HSF10/NewFinanceAnalysis/Index?type=web&code=${r.market}${r.code}">东方财富财务分析</a></p>`:'';
 return `<div id="readerBar"><div class="readBarInner"><a href="/#library" class="returnList"><span class="backIcon">${icon('right')}</span>研报历史</a><span class="readingName">${esc(r.name)} · ${esc(r.mode)}</span>
 <div class="readControls"><button id="tocToggle" aria-expanded="false" aria-controls="tocMenu">${icon('investment-checklist')}目录</button><button data-font="-1" title="减小字号" aria-label="减小字号">A−</button><button data-font="1" title="增大字号" aria-label="增大字号">A+</button><button id="readerPrint">打印</button><button class="readExport" data-action="export">${icon('download')}导出<span>报告</span></button></div></div><div id="tocMenu" hidden>${jump}</div><div id="readingProgress"></div></div>
 <div class="readingLayout"><article id="paper"><div class="paperHead"><div class="paperBrand"><img alt="" src="/brand.svg">AI Berkshire <span>研究报告</span></div><h1>${esc(title)}</h1>
 <div class="paperMeta"><span>${esc(r.mode)}</span><span>${esc(r.engine)}</span>${code?`<span>${code}</span>`:''}<time>${esc(r.created)}</time>${r.year?`<span>年报截至 ${esc(r.year)} 年</span>`:''}</div></div>
 ${reviewSlot(r.id)}<div class="prose">${body}</div><div class="readNotes">${orig}${r.usage?`<p>${esc(r.usage.model)} · 输入 ${esc(r.usage.prompt_tokens)} / 输出 ${esc(r.usage.completion_tokens)} tokens</p>`:''}仅供学习与研究，重要数据请核对原始披露。本报告不构成投资建议。</div>
 <div class="readEnd">${r.skill?`<a class="secondary" href="/?reuse=${encodeURIComponent(r.id)}#skills/${encodeURIComponent(r.skill)}">复用输入</a>`:''}<button class="secondary" data-action="export">${icon('download')}导出报告</button><button class="danger" data-action="delete">删除报告</button></div></article>
 <aside class="outline"><div class="outlineTitle"><strong>报告目录</strong><span id="readPercent">0%</span></div><div id="tocLinks">${jump}</div><button class="readTop">${icon('up')}回到顶部</button></aside></div>
 <button class="floatingTop readTop" title="回到顶部" aria-label="回到顶部" hidden>${icon('up')}</button>`;
}
async function initReader(id){
 page='reader';document.body.classList.add('reading');const root=$('#readingPage');root.hidden=false;
 root.innerHTML='<div class="waiting">正在打开本机研报…</div>';
 try{
  if(!/^[a-f0-9]{24}$/.test(id))throw Error('报告地址无效。');
  const [init,r]=await Promise.all([api('init'),api('report?id='+encodeURIComponent(id))]);key=init.key;opened=r;
  document.title=r.name+' · '+r.mode+' | AI Berkshire';root.innerHTML=readerMarkup(r);const supplement=loadReviews(root,r);
  if(r.skill==='investment-team'){
   const outputs=[...root.querySelectorAll('[data-action="export"],#readerPrint')];
   outputs.forEach(el=>el.disabled=true);
   supplement.catch(()=>null).then(v=>markTiers(r,root,v)).catch(()=>{
    r.tierNote='暂时无法核对股价档位。';
    const panel=root.querySelector('.tierPosition');
    if(panel)panel.textContent=r.tierNote;
   }).finally(()=>outputs.forEach(el=>el.disabled=false));
  }
  const headings=$$('.prose h2[id]'),links=$$('#tocLinks a'),drawer=$('#tocMenu'),toggle=$('#tocToggle');
  const posKey='brk:reader:'+id;let font=Number(localStorage.getItem('brk:font'))||17;
  const updateFont=()=>{root.style.setProperty('--reader-font',font+'px');$$('[data-font]').forEach(b=>b.disabled=Number(b.dataset.font)<0?font<=14:font>=23)};
  updateFont();
  const hide=()=>{drawer.hidden=true;toggle.setAttribute('aria-expanded','false')};
  toggle.onclick=()=>{drawer.hidden=!drawer.hidden;toggle.setAttribute('aria-expanded',String(!drawer.hidden))};
  document.addEventListener('keydown',e=>{if(e.key==='Escape')hide()});
  document.addEventListener('click',e=>{if(!e.target.closest('#readerBar'))hide()});
  const go=(el)=>{hide();if(el)el.scrollIntoView({block:'start'});else window.scrollTo(0,0)};
  root.addEventListener('click',e=>{
   const a=e.target.closest('[data-chapter]');if(a&&!e.ctrlKey&&!e.metaKey&&!e.shiftKey){e.preventDefault();go(document.getElementById(a.dataset.chapter));return}
   if(e.target.closest('.readTop'))go(null);
   const size=e.target.closest('[data-font]');if(size){const anchor=headings.filter(x=>x.getBoundingClientRect().top<100).at(-1);const prev=anchor?.getBoundingClientRect().top;
    font=Math.min(23,Math.max(14,font+Number(size.dataset.font)));localStorage.setItem('brk:font',font);updateFont();if(anchor)window.scrollBy(0,anchor.getBoundingClientRect().top-prev);progress()}
  });
  $('#readerPrint').onclick=()=>window.print();
  let active=-1,writeTimer;
  function remember(){if(!readingDeleted&&document.documentElement.scrollHeight>innerHeight)localStorage.setItem(posKey,String(scrollY))}
  function progress(){
   const end=document.documentElement.scrollHeight-innerHeight,ratio=end>0?Math.min(1,Math.max(0,scrollY/end)):1;
   $('#readingProgress').style.transform=`scaleX(${ratio})`;$('#readPercent').textContent=Math.round(100*ratio)+'%';$('.floatingTop').hidden=scrollY<550;
   const next=ratio>.999?headings.length-1:Math.max(0,headings.filter(x=>x.getBoundingClientRect().top<=110).length-1);
   if(active!==next){active=next;links.forEach((l,i)=>{l.classList.toggle('current',i===next);if(i===next)l.setAttribute('aria-current','location');else l.removeAttribute('aria-current')});
    const el=links[next],list=$('#tocLinks');if(el&&list.clientHeight){const diff=el.getBoundingClientRect().top-list.getBoundingClientRect().top;if(diff<0||diff+el.offsetHeight>list.clientHeight)list.scrollTop+=diff-list.clientHeight/3}}
   clearTimeout(writeTimer);writeTimer=setTimeout(remember,300);
  }
  window.addEventListener('pagehide',remember);window.addEventListener('resize',progress);window.addEventListener('scroll',progress,{passive:true});
  const chapter=headings.find(x=>'#'+x.id===location.hash),stored=Number(localStorage.getItem(posKey));
  if(chapter)go(chapter);else if(stored>0)window.scrollTo(0,stored);progress();
 }catch(e){root.innerHTML=`<div class="waiting"><h2>无法打开研报</h2><p>${esc(e.message)}</p><a href="/#library">返回研报历史</a></div>`}
}

async function openMarketBoard(){
 if(typeof marketPage!=='function'){
   const root=$('#market');root.textContent='正在重新加载研究清单…';
   const script=document.createElement('script');
   script.src='/market.js';
   script.onerror=()=>{root.textContent='研究页面资源加载失败，请稍后重新点击全市场研究。'};
   script.onload=()=>{if(page==='market'&&typeof marketPage==='function')marketPage()};
   document.head.appendChild(script);
 }else marketPage();
}
