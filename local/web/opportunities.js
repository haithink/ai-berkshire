'use strict';
/* Shared by portfolio, BookLab and the standalone dividend study. All data is read-only. */
window.BuyCandidates=(()=>{
 const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 const fmt=(n,d=2)=>Number.isFinite(n)?n.toFixed(d):'—',pct=n=>fmt(n)+'%',tick=(k,x)=>'<span class="bc-tag '+k+'">'+esc(x)+'</span>';
 const table=(headers,rows)=>'<div class="bc-scroll"><table><thead><tr>'+headers.map(t=>'<th>'+t+'</th>').join('')+'</tr></thead><tbody>'+rows.join('')+'</tbody></table></div>';
 const row=(cells,more)=>'<tr>'+cells.map(x=>'<td>'+x+'</td>').join('')+'</tr><tr hidden><td colspan="'+cells.length+'"><div class="bc-detail">'+more+'</div></td></tr>';
 const expand=(i,label)=>'<button type="button" data-expand="'+i+'" aria-expanded="false">'+label+' <span>⌄</span></button>';
 function mount(root,{data,held,onStock}={}){
  const live=!data,own=new Set(held||[]),get=q=>root.querySelector(q);
  let active='stocks',pg=0,red=false,only=false,needle='',size=1,strict=false,raw=data,busy=false;
  root.classList.add('bc');
  root.innerHTML='<div class="bc-top"><h2>当前买入候选 <small>估值初筛 · 待复核</small></h2><div class="bc-controls">'+
   (live?'<a href="/#paper" data-paper>模拟仓跟踪 ↗</a><button type="button" data-refresh>重新筛选</button>':'<span>固定快照</span>')+
   '<button type="button" data-fold aria-expanded="true">收起</button></div></div>'+
   '<div class="bc-date" role="status"></div><div class="bc-body"><div class="bc-controls"><div class="bc-tabs">'+
   '<button type="button" data-tab="stocks"></button><button type="button" data-tab="indices"></button></div>'+
   '<label><input type="checkbox" data-red>只看红利类</label>'+
   (held?'<label><input type="checkbox" data-held>只看已持有</label>':'')+
   '<label data-margin><input type="checkbox" data-strict>中性边际 ≥ 30%</label>'+
   '<label data-scale hidden>基金规模<select aria-label="基金规模下限"><option value="1">≥ 1 亿</option><option value="5">≥ 5 亿</option><option value="10">≥ 10 亿</option><option value="0">不限</option></select></label>'+
   '<input type="search" aria-label="搜索买入候选" placeholder="名称、代码或行业"></div>'+
   '<div class="bc-status" aria-live="polite"></div><div class="bc-results"></div><div class="bc-pager"></div>'+
   '<details class="bc-help"><summary>入选条件和覆盖范围</summary><div></div></details></div>';
  const mark=c=>own.has(c)?tick('owned','已持有'):'';
  const title=(r,i)=>expand(i,esc(r.name))+' '+mark(r.code)+'<small>'+esc(r.code)+(r.sector?' · '+esc(r.sector):'')+'</small>';
  const matches=s=>String(s).toLowerCase().includes(needle);
  function stockRow(r,i){
    let research=({done:fmt(r.score,1)+' 分',gap:'研究中断',queued:'待研究',running:'研究中'})[r.state]||'暂无研究';
    const note=r.note?'<p><strong>四角色摘要</strong>　'+esc(r.note)+'</p>':r.state==='done'?'<p>四角色研究已汇总，完整内容请在投研工作台核实。</p>':'<p>四角色研究尚未完成，需核实业务和风险。</p>';
    return row([title(r,i),fmt(r.price),r.basis+' '+pct(r.rank),pct(r.divYield),pct(r.roe5),'<b>'+pct(r.margin)+'</b>',fmt(r.values[0]),esc(research)+(r.gaps?' · 待核':'')],
      '<p>悲观 / 中性 / 乐观估值　<strong>'+r.values.map(a=>fmt(a)).join(' / ')+' 元</strong>　按悲观估值测算，较现价变化 '+pct(100*(r.values[0]/r.price-1))+'</p>'+
      '<p>PE '+fmt(r.pe)+'　PB '+fmt(r.pb)+'　连续盈利 '+r.profitYears+' 年　连续分红 '+r.divYears+' 年　'+esc(r.period)+' 归母利润同比 '+pct(r.earnChange)+'</p>'+
      '<p><strong>需复核</strong>　'+esc(r.focus)+'</p>'+note+
      (onStock&&r.state?'<button type="button" data-stock="'+esc(r.code)+'">查看全市场研究 ↗</button>':''));
  }
  function fundRow(r,i){
    const f=r.filtered[0],ref=r.score<=20;
    const tags=r.filtered.map(a=>'<div><span>'+esc(a[0])+'　'+esc(a[1])+' '+mark(a[0])+'</span><b>'+(a[2]==null?'规模未知':fmt(a[2])+' 亿')+'</b></div>').join('');
    return row([title(r,i),'<b class="'+(ref?'':'bc-muted')+'">'+fmt(r.score)+'</b>',fmt(r.pe),fmt(r.pb,3),pct(r.dy),esc(f[0])+' '+mark(f[0])+'<small>'+esc(f[1])+'</small>',fmt(f[2]),expand(i,r.filtered.length+' 只')],
      '<p>五年有效样本 '+r.obs+' 天　PE 分位 '+pct(r.ranks[0])+'　PB 分位 '+pct(r.ranks[1])+'　股息率分位 '+pct(r.ranks[2])+'</p>'+
      (ref?'':'<p>高于 20 分门槛 '+fmt(r.score-20)+' 分，暂未入选。</p>')+
      '<p><strong>符合当前筛选的场内 ETF</strong>　'+esc(r.asof)+' 规模快照，按规模降序</p><div class="bc-funds">'+tags+'</div><p>买入前另核实基金费率、跟踪偏差、成交额和折溢价。行业指数需特别关注盈利周期。</p>');
  }
  function render(){
    if(!raw)return;
    const a=raw.stocks,b=raw.indices,isStock=active==='stocks',t=raw[active];
    const stocks=a.rows.filter(r=>(!red||r.red)&&(!only||own.has(r.code))&&(!strict||r.margin>=30)&&matches([r.code,r.name,r.sector].join(' ')));
    const indices=b.rows.filter(r=>!red||r.red).map(r=>{
      const hit=matches(r.name+' '+r.code);
      return {...r,filtered:r.etfs.filter(f=>(!only||own.has(f[0]))&&(!size||f[2]>=size)&&(hit||matches(f[0]+' '+f[1])))};
    }).filter(r=>r.filtered.length);
    const cheap=indices.filter(r=>r.score<=20),n=new Set(cheap.flatMap(r=>r.filtered.map(f=>f[0]))).size;
    const rows=isStock?stocks:cheap;
    for(const el of root.querySelectorAll('[data-tab]')){
      const k=el.dataset.tab;el.setAttribute('aria-pressed',String(k===active));
      el.textContent=k==='stocks'?'个股 '+(a.error?'—':stocks.length+' 只'):'指数 ETF '+(b.error?'—':n+' 只 · '+cheap.length+' 个指数');
    }
    get('[data-scale]').hidden=isStock;get('[data-margin]').hidden=!isStock;
    get('.bc-date').textContent=(live?'本地数据':'截至 '+raw.asof+' 的历史筛选')+'　·　个股 '+(a.day||'不可用')+'　·　指数 '+(b.day||'不可用')+'　·　ETF 对应关系 '+(b.fundDay||'不可用')+(a.error||b.error?'　·　部分来源暂停筛选':'');
    get('.bc-help div').innerHTML='<p>对全市场研究库的 '+(a.total??'—')+' 家活跃 A 股做筛选，沿用非 ST 股票池。金融及资产类看 PB，其余看 PE。要求主指标近五年正值分位 ≤ 20%，中性安全边际 ≥ '+(strict?30:20)+'%，连续盈利 ≥ 5 年、连续分红 ≥ 3 年、最近完整年度股息率为正、五年 ROE 中位数 ≥ 8%、最新归母利润同比 ≥ −20%。排除模型有风险标记、数据缺项、年限不足或行情过期的公司。中性安全边际 = 1 − 现价 ÷ 中性估值。四角色评分另列，不作为筛选条件。</p>'+
    '<p>理杏仁 '+(b.total??'—')+' 个指数中，'+(b.mapped??'—')+' 个有可识别场内 ETF，'+(b.covered??'—')+' 个具备五年历史、至少 1,050 条有效观测和同日估值。分数为 PE 分位、PB 分位、100% 减股息率分位的均值，越低越便宜，≤ 20 分入选。仅纳入沪深场内被动 ETF，剔除增强、联接、杠杆和反向产品。按跟踪指数合并展示。行业主题和跨境指数也在范围内，阈值从红利研究沿用，未逐个指数回测。</p>'+
    '<p>“只看红利类”要求个股连续分红 ≥ 5 年且股息率 ≥ 3%，指数名称含红利或股息。筛选只使用生成日 7 天内的股票与指数报价、ETF 映射。'+(live?'打开页面时读取本地库，可手动重新筛选，不会下单或重新生成研报。':'本页按生成日保留快照，最新结果请看 AI Berkshire 的“我的持仓诊断”。')+'</p>';
    const preview=!isStock&&!rows.length&&!t.error&&indices.length;
    let list=preview?indices.slice(0,3):rows;
    const max=Math.max(1,Math.ceil(list.length/6));
    pg=Math.min(max-1,Math.max(0,pg));
    get('.bc-status').textContent=t.error||(!rows.length?(preview?'没有达到 20 分门槛的指数。以下仅列最接近的观察对象，均未入选。':'当前条件下没有买入候选。可调整筛选或清空搜索。'):
      isStock?'按中性安全边际排序。点击公司名查看风险，四角色结论请单独核实。':
      '按五年估值分数从低到高排列。显示匹配产品中规模最大的一只，点击可展开全部。低分只表示相对便宜。');
    get('.bc-results').innerHTML=list.length?table(isStock?['公司 / 行业','现价','五年分位','股息率','五年 ROE','中性边际','悲观估值','四角色']:['跟踪指数','估值分数','PE','PB','股息率','场内产品','规模(亿)','匹配产品'],list.slice(pg*6,pg*6+6).map(isStock?stockRow:fundRow)):'';
    get('.bc-pager').innerHTML=max>1?'<button type="button" data-step="-1" '+(!pg?'disabled':'')+'>上一页</button> '+(pg+1)+' / '+max+' <button type="button" data-step="1" '+(pg===max-1?'disabled':'')+'>下一页</button>':'';
  }
  async function load(force){
    if(busy)return;
    busy=true;get('[data-refresh]').disabled=true;get('.bc-date').textContent='正在核对本地行情、估值与 ETF 对应关系…';
    try{
      const r=await fetch('/api/opportunities'+(force?'?refresh=1':''),{cache:'no-store'});
      if(!r.ok)throw Error();
      raw=await r.json();pg=0;render();
    }catch{
      raw=null;get('.bc-date').textContent='暂时无法读取候选，请重新筛选。';
      for(const k of ['.bc-results','.bc-status','.bc-pager','.bc-help div']) get(k).textContent='';
      get('[data-tab="stocks"]').textContent='个股 —';get('[data-tab="indices"]').textContent='指数 ETF —';
    }finally{busy=false;get('[data-refresh]').disabled=false}
  }
  root.onclick=e=>{
    if(e.target.closest('[data-paper]')&&document.querySelector('#paper')){e.preventDefault();goPage('paper');return}
    const btn=e.target.closest('button');if(!btn)return;
    const d=btn.dataset;
    if('refresh' in d)return load(true);
    if('fold' in d){const b=get('.bc-body');b.hidden=!b.hidden;btn.textContent=b.hidden?'展开':'收起';btn.setAttribute('aria-expanded',String(!b.hidden));return}
    if('expand' in d){const tr=btn.closest('tr'),next=tr.nextElementSibling;next.hidden=!next.hidden;for(const el of tr.querySelectorAll('[data-expand]'))el.setAttribute('aria-expanded',String(!next.hidden));return}
    if(d.stock&&onStock)return onStock(d.stock);
    if(d.tab){active=d.tab;pg=0}
    else if(d.step)pg+=Number(d.step);
    else return;
    render();
  };
  root.oninput=()=>{
    pg=0;red=get('[data-red]').checked;only=!!get('[data-held]')?.checked;strict=get('[data-strict]').checked;
    needle=get('input[type=search]').value.trim().toLowerCase();size=Number(get('select').value);render()
  };
  if(live)load(false);else render();
 }
 return {mount}
})();
