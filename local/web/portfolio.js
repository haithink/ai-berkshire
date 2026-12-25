'use strict';
// The only requests on this page are local read-only GETs. Scenarios live in this view only.
const portfolioPage = (() => {
  const root = $('#portfolio');
  const find = s => root.querySelector(s);
  const palette = ['#275ff3','#11a594','#7699fc','#6856b9','#ce8b37','#35a7d0','#b390d3','#8094b5','#708a6c','#9ca7bc','#ccd4e3'];
  const money = x => num(x);
  const pct = (x,d=2) => num(x,'%',d);
  const price = x => num(x,'',x!=null && Math.round(x*100)/100!==x?3:2);
  const delta = (x,unit='',d=2) => `<span class="${color(x)}">${x>0?'+':''}${num(x,unit,d)}</span>`;
  const archive = '<a class="pf-archive" target="_blank" rel="noopener" href="/review/603556-20261217">海兴电力 · 决策档案 ↗</a>';
  const id = p => p.market+p.code;
  const weight = amount => data.nav && amount!=null ? amount/data.nav*100 : null;
  const byId = () => data.positions.find(p=>id(p)===chosen);
  let data, chosen='', filter='all', query='', sortOrder='default', runs=0, reads=0, entries=[], bands=[], currentBand, activeReport;
  const lastSkill={stock:'investment-research',other:'dyp-ask'};
  // The form receives only a public security identifier, never a position object.
  const generalSkills=['dyp-ask','thesis-tracker','thesis-drift','news-pulse','investment-memo-craft','eval-bench'];
  function applicable(s,isStock){
    return generalSkills.includes(s.id) || (isStock && s.fields.some(f=>f.key==='subject' && ['stock','stocks'].includes(f.kind)));
  }
  async function skillPicker(p){
    const panel=find('#pf-skills');
    const holding={name:p.name,code:p.code,isStock:p.category==='A 股个股'};
    const kind=holding.isStock?'stock':'other';
    try{
      const items=(await ensureSkillCatalog()).filter(s=>applicable(s,holding.isStock));
      if(!panel.isConnected)return;
      if(!items.length)throw Error('暂无适用技能');
      const groups=[...new Set(items.map(s=>s.group))];
      panel.innerHTML=`<div class="pf-skill-row"><label for="pf-skill">研究技能</label>
        <select id="pf-skill">${groups.map(g=>`<optgroup label="${esc(g)}">${items.filter(s=>s.group===g).map(s=>`<option value="${esc(s.id)}">${esc(s.title)}</option>`).join('')}</optgroup>`).join('')}</select>
        <button type="button" class="primary" id="pf-use-skill">${icon('spark')}使用技能</button></div>
        <small id="pf-skill-desc"></small><small>仅带入名称和代码，不带入持仓金额、数量或盈亏。${holding.isStock?'':'非 A 股个股不附加公司财报。'}</small>`;
      const select=find('#pf-skill');
      select.value=items.find(s=>s.id===lastSkill[kind])?.id||items[0].id;
      const describe=()=>{
        lastSkill[kind]=select.value;
        find('#pf-skill-desc').textContent=skillBy(select.value).desc;
      };
      select.onchange=describe;describe();
      find('#pf-use-skill').onclick=()=>{
        if(!panel.isConnected || page!=='portfolio' || byId()!==p)return;
        const label=holding.name+' '+holding.code;
        const subject=select.value==='dyp-ask'?`如何判断${label}是否值得长期投资？哪些事实会推翻这一判断？`:label;
        gotoSkill(select.value,{subject},false,holding);
      };
    }catch(err){
      if(!panel.isConnected)return;
      panel.innerHTML=`<small>${esc(err.message)}</small><button type="button" class="link">重新加载技能</button>`;
      panel.querySelector('button').onclick=()=>skillPicker(p);
    }
  }
  const card = (k,v,s) => `<div><small>${k}</small><strong>${v}</strong><small>${s}</small></div>`;
  const retry = `<button class="secondary" data-pf="refresh">${icon('refresh')}重新读取</button>`;
  function overall(){
    const ps=data.positions, five=ps.slice(0,5).reduce((s,p)=>s+p.value,0);
    const covered=ps.filter(p=>p.reports.length).length;
    const categories=new Map();
    for(const p of ps)categories.set(p.category,(categories.get(p.category)||0)+p.value);
    entries=Array.from(categories).sort((a,b)=>b[1]-a[1]);
    if(data.cash>0)entries.push(['可用现金',data.cash]);
    const gap=data.nav!=null && data.cash!=null ? data.nav-data.cash-data.value : null;
    if(gap>0.005)entries.push(['未分类差额',gap]);
    const total=entries.reduce((s,e)=>s+e[1],0);
    const age=Date.now()-data.ts*1000;
    const warn=age>40000?'历史快照':'导出快照';
    root.innerHTML=`<div class="pf-toolbar"><div><b>${warn}</b> ${esc(data.stamp)} · 全部账户 · 人民币</div><div>${archive}${retry}</div></div>
      ${data.nav?'':'<div class="pf-alert">账户资产与持仓未同步，暂不计算账户占比或期末资产。</div>'}
      <section class="card pf-summary"><div class="pf-stats">
        ${card('账户总资产',money(data.nav),'可用现金　'+money(data.cash))}
        ${card('证券市值',money(data.value),ps.length+' 项持仓 · '+covered+' 项有研报')}
        ${card('持仓浮盈亏',delta(data.pnl),ps.filter(p=>p.pnl<0).length+' 项浮亏 · 非累计收益')}
        ${card('前五大占总资产',pct(weight(five)),ps.length?'最大持仓　'+esc(ps[0].name)+' '+pct(weight(ps[0].value)):'暂无持仓')}
      </div><div class="pf-strip">${entries.map(([k,v],i)=>`<span style="flex:${Math.max(0,v)};background:${palette[i%palette.length]}" title="${esc(k)} ${pct(weight(v))}"></span>`).join('')}</div>
      <div class="pf-legend">${entries.map(([k,v],i)=>`<span title="${money(v)} 元"><i style="background:${palette[i%palette.length]}"></i>${esc(k)} <b>${pct(weight(v),1)}</b></span>`).join('')}</div>
      <details class="pf-details"><summary>组合压力测试与分类明细</summary><div class="pf-combo"><div><label>冲击范围<select id="pf-scope"><option value="all">全部证券</option><option value="top">前五大持仓</option>${Array.from(categories.keys()).map(k=>`<option>${esc(k)}</option>`).join('')}</select></label><label>同步跌幅（%）<input id="pf-shock" type="number" min="0" max="100" value="10"></label><p id="pf-hit" aria-live="polite"></p></div>
      <div>${entries.map(([k,v])=>`<div class="between"><span>${esc(k)}</span><b>${money(v)} 元</b></div>`).join('')}</div></div></details>
      <small class="pf-caption">按证券代码及名称粗分，不穿透基金。${gap!=null&&gap<-.005?'各项资产合计超过净资产，请核对负债及现金。':''}${Math.abs(total-(data.nav??data.value))>.1?'色带按已列项目合计归一。':''}快照不是实时行情，重新读取不会触发交易或生成报告。</small></section>
      <section id="pf-candidates" class="card" aria-label="当前买入候选"></section>
      <div class="pf-layout"><section class="card pf-list"><div class="between"><h2>持仓清单</h2><small id="pf-count"></small></div><input type="search" id="pf-query" aria-label="搜索持仓" placeholder="搜索名称或证券代码" value="${esc(query)}">
      <div class="pf-tabs">${[['all','全部'],['equity','A 股'],['report','有研报'],['loss','浮亏']].map(([k,v])=>`<button data-filter-pf="${k}">${v}</button>`).join('')}</div>
      <label class="pf-sort">排序<select id="pf-sort" aria-label="持仓排序">
        <option value="default">默认（研报优先）</option>
        <option value="desc">盈亏额从高到低</option>
        <option value="asc">盈亏额从低到高</option>
        <option value="margin">安全边际从高到低</option>
        <option value="marginLow">安全边际从低到高</option>
        <option value="cheap">历史低估程度从高到低</option>
      </select></label>
      <div id="pf-sort-info" aria-live="polite"></div><div class="between pf-columns"><small>名称 / 仓位</small><small>市值 / 盈亏额（元）</small></div>
      <div id="pf-rows"></div></section>
      <section id="pf-detail" class="card" aria-label="个股诊断"></section></div>`;
    function impact(){
      const scope=find('#pf-scope').value, shock=find('#pf-shock').valueAsNumber;
      const exposure=scope==='all'?data.value:scope==='top'?five:categories.get(scope);
      const loss=-exposure*shock/100;
      find('#pf-hit').innerHTML=!(shock>=0&&shock<=100)?'请输入 0 至 100 的跌幅。':`受影响市值 ${money(exposure)} 元<br>损益 ${delta(loss)} 元 · 账户 ${delta(weight(loss),'%',3)}<br>期末资产 ${money(data.nav?data.nav+loss:null)} 元`;
    }
    find('#pf-scope').onchange=impact;find('#pf-shock').oninput=impact;impact();
    find('#pf-sort').value=sortOrder;
    find('#pf-sort').onchange=e=>{sortOrder=e.target.value;list();find('#pf-rows').scrollTop=0};
    find('#pf-query').oninput=e=>{query=e.target.value;list()};
    const initial=chosen;list();if(initial===chosen)detail();
  }
  function compareHoldings(a,b){
    if(sortOrder==='default')return Number(!!b.reports.length)-Number(!!a.reports.length)||b.value-a.value;
    const field=sortOrder==='cheap'?'cheap':sortOrder.startsWith('margin')?'margin':null;
    const x=field?a.valuation?.[field]:a.pnl,y=field?b.valuation?.[field]:b.pnl;
    const hasA=Number.isFinite(x), hasB=Number.isFinite(y);
    if(hasA!==hasB)return hasA?-1:1;
    if(hasA && x!==y)return sortOrder==='asc'||sortOrder==='marginLow'?x-y:y-x;
    return b.value-a.value||id(a).localeCompare(id(b));
  }
  function list(){
    const matches=data.positions.filter(p=>(filter==='all'||(filter==='equity'?p.category==='A 股个股':filter==='report'?p.reports.length:p.pnl<0))&&(p.name+id(p)).toLowerCase().includes(query.trim().toLowerCase()));
    // Only reorder the filtered copy; portfolio concentration uses the original value order.
    const sorted=matches.sort(compareHoldings);
    find('#pf-sort-info').textContent=data.valuationError?'本地估值暂不可用，已显示原始持仓。':sortOrder==='cheap'?'银行、建筑、养殖看 PB，其余适用行业看 PE。历史分位越低越靠前，含仅供参考的情景。缺值排末尾。':sortOrder.startsWith('margin')?'安全边际 = 1 − 现价 ÷ 中性估值。仅情景参考和无估值的持仓排在末尾。':'';
    find('#pf-detail').hidden=!sorted.length;
    if(sorted.length&&!sorted.some(p=>id(p)===chosen)){chosen=id(sorted[0]);detail()}
    root.querySelectorAll('[data-filter-pf]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.filterPf===filter));
    find('#pf-count').textContent=matches.length+' / '+data.positions.length+' 项';
    find('#pf-rows').innerHTML=sorted.map(p=>`<button data-holding="${esc(id(p))}" aria-pressed="${chosen===id(p)}"><span><b>${esc(p.name)}</b>${p.reports.length?'<em>研报</em>':''}<small>${esc(p.code)}　${pct(weight(p.value))}</small></span><span>${money(p.value)}<small>${delta(p.pnl)}</small></span>${Valuation.row(p.valuation)}</button>`).join('')||'<p class="pf-empty">没有匹配的持仓</p>';
  }
  function detail(){
    const p=byId(); ++reads;
    if(!p){find('#pf-detail').innerHTML='<p class="pf-empty">暂无可诊断持仓</p>';return}
    const r=p.reports;
    const pnlPct=p.basis>0 && p.pnl!=null?p.pnl/p.basis*100:null;
    find('#pf-detail').innerHTML=`<div class="between pf-title"><div><h2>${esc(p.name)} <small>${esc(id(p))}</small></h2><small>${esc(p.category)} · 占总资产 ${pct(weight(p.value))} · 浮盈亏率 ${delta(pnlPct,'%')}</small></div><div><strong>${price(p.price)}</strong><small>快照价 / 元</small></div></div>
    <div class="pf-metrics">${[['持有数量',num(p.quantity,'',0)],['单位成本',num(p.cost,'',4)],['持仓市值',money(p.value)],['持仓浮盈亏',delta(p.pnl)]].map(([k,v])=>`<div><small>${k}</small><b>${v}</b></div>`).join('')}</div>
    ${Valuation.card(p.valuation)}
    <div id="pf-skills"><small>正在加载研究技能…</small></div>
    <div class="between pf-rhead"><h3>个股研报</h3>${r.length>1?`<select aria-label="选择研报" id="pf-report">${r.map((item,i)=>`<option value="${i}">${esc(item.created)} · ${esc(item.mode)}</option>`).join('')}</select>`:''}</div><div id="pf-note"></div><div id="pf-analysis"></div>`;
    skillPicker(p);
    if(r.length>1)find('#pf-report').onchange=e=>excerpt(r[e.target.value]);
    excerpt(r[0]);
  }
  async function excerpt(r){
    const token=++reads;
    activeReport=r;bands=[];currentBand=null;
    find('#pf-analysis').innerHTML='';find('#pf-note').textContent='读取本地研报…';
    let text='',problem='';
    if(r){
      try{const a=await api('portfolio/excerpt?id='+encodeURIComponent(r.id));if(token!==reads)return;bands=a.bands;text=a.headline.replace(/^>\s*/,'')}
      catch(e){if(token!==reads)return;problem=e.message}
    }
    find('#pf-note').innerHTML=r?`<div class="pf-report"><div class="between"><b>${esc(r.mode)}</b><a href="/?report=${encodeURIComponent(r.id)}" target="_blank" rel="noopener">阅读原文 ↗</a></div><small>${esc(r.created)} · 按${esc(r.match)}匹配 · 研报假设待核验</small><p>${esc(problem||text||'请阅读原文核对估值及风险。')}</p></div>`:'<p class="pf-empty">暂无匹配研报。可手动输入参考价值，或仅做价格压力测试。</p>';
    currentBand=byId().valuation?null:bands.find(b=>b.name==='稳健型')||bands[0];analysis();
  }
  function analysis(){
    const p=byId();
    const v=p.valuation,base=v?.margin!=null&&v.price===p.price?v.values[1]:null;
    const required=find('#pf-discount')?.value??'20';
    find('#pf-analysis').innerHTML=`<div class="between pf-rhead"><h3>安全边际试算</h3><small>可手动调整，仅在本页生效</small></div>
      ${bands.length?`<div class="pf-bands">${base!=null?`<button data-pf-band="base" aria-pressed="${!currentBand}">模型中性<b>${price(base)}</b></button>`:''}${bands.map((b,i)=>`<button data-pf-band="${i}" aria-pressed="${b===currentBand}">${esc(b.name)}<b>${price(b.low)} – ${price(b.high)}</b></button>`).join('')}</div>`:''}
      <p class="pf-desc">${currentBand?esc(currentBand.assumption)+'。'+esc(currentBand.reason):base!=null?'默认采用本地模型中性估值。选择原文区间可改用其上沿试算。':v?'本地模型未给出可用于本次快照的安全边际，请自行设定参考价值。':activeReport?'未提取到明确的人民币每股价格区间，请查阅原文后手动估值。':'未设参考价值，不推断该证券是否低估。'}</p>
      <div id="pf-exposure"></div><div class="pf-fields"><label>参考价值（元）<input id="pf-fair" type="number" min="0" step="any" placeholder="手动输入" value="${currentBand?.high??base??''}"></label><label>要求折价（%）<input id="pf-discount" type="number" min="0" max="100" value="${esc(required)}"></label><div id="pf-margin" aria-live="polite"></div></div>
      <small id="pf-calc"></small>
      <div class="between pf-rhead"><h3>个股压力测试</h3><small>其他资产不变</small></div>
      <div class="pf-custom"><label>模拟价格（元）<input id="pf-target" type="number" min="0" step="any" value="${currentBand?.high??(p.price>0?(p.price*.9).toFixed(3):'')}"></label><span id="pf-future" aria-live="polite"></span></div>
      <div class="pf-scroll"><table><thead><tr><th>情景价</th><th>新增损益</th><th>减半后损益</th><th>账户影响</th></tr></thead><tbody id="pf-scenarios"></tbody></table></div>
      <small class="pf-caption">${v?.values?'包含模型三种情景，均仅供压力测试。':''}${bands.length?'采用报告区间端点':'采用快照价 ±10%、−20%'}及自定义价格。账户影响按当前持有数量的新增损益 ÷ 账户总资产计算；减半指按快照价卖出一半并持有现金，不计税费与分红。仅为情景测算。</small>`;
    function recalc(){
      const fair=find('#pf-fair').valueAsNumber,discount=find('#pf-discount').valueAsNumber;
      const valid=fair>0&&fair<1e9&&discount>=0&&discount<=100&&p.price>0;
      const margin=valid?(1-p.price/fair)*100:null;
      find('#pf-margin').innerHTML=valid?`<b>${pct(margin)}</b><small>${margin+1e-9>=discount?'达到要求折价':'未达到要求折价'}</small>`:'<b>待估值</b>';
      const change=fair*p.quantity-p.value;
      find('#pf-exposure').innerHTML=valid?`若价格变为 <b>${price(fair)}</b> 元，持仓市值将变动 ${delta(change)} 元，约占账户 ${delta(weight(change),'%',3)}。`:'';
      find('#pf-calc').textContent=valid?`${fair===currentBand?.high?'以所选区间上沿作参考，并非内在价值结论':fair===base?'采用本地模型中性估值':'手动参考值'}。安全边际 = 1 − 快照价 ÷ 参考价值；要求折价对应 ${num(fair*(1-discount/100),'',p.category==='A 股个股'?2:3)} 元。`:'请核对正数参考价值、有效快照价与 0–100% 折价。';
    }
    function scenario(){
      const t=find('#pf-target').valueAsNumber,valid=t>=0&&t<1e9;
      const prices=bands.length?bands.flatMap(b=>[b.low,b.high]):p.price>0?[.8,.9,1.1].map(k=>+(k*p.price).toFixed(3)):[];
      if(v?.values)prices.push(...v.values);
      if(valid)prices.push(t);
      const diff=v=>v*p.quantity-p.value;
      find('#pf-future').innerHTML=valid?`新增 ${delta(diff(t))} 元<br>期末资产 ${money(data.nav?data.nav+diff(t):null)} 元`:'请填写有效的非负价格';
      find('#pf-scenarios').innerHTML=[...new Set(prices)].sort((a,b)=>a-b).map(v=>`<tr class="${t===v?'pf-active':''}"><td>${price(v)}${[" 保守"," 中性"," 乐观"][p.valuation?.values?.indexOf(v)]||""}</td><td>${delta(diff(v))}</td><td>${delta(diff(v)/2)}</td><td>${delta(weight(diff(v)),'%',3)}</td></tr>`).join('');
    }
    find('#pf-fair').oninput=find('#pf-discount').oninput=recalc;find('#pf-target').oninput=scenario;recalc();scenario();
  }
  root.addEventListener('click',e=>{
    const b=e.target.closest('button');if(!b)return;
    const d=b.dataset;
    if(d.pf==='refresh')return loadPortfolio();
    if(d.filterPf){filter=d.filterPf;list()}
    if(d.holding){chosen=d.holding;root.querySelectorAll('[data-holding]').forEach(el=>el.setAttribute('aria-pressed',el===b));detail();if(innerWidth<=820)find('#pf-detail').scrollIntoView({block:'start'})}
    if(d.pfBand!=null){currentBand=d.pfBand==='base'?null:bands[Number(d.pfBand)];analysis()}
  });
  async function loadPortfolio(){
    const token=++runs;++reads;
    root.innerHTML='<div class="card waiting" role="status">正在读取本机持仓与研报…</div>';
    try{
      const next=await api('portfolio/valued').catch(async()=>({...await api('portfolio'),valuationError:true}));if(token!==runs)return;data=next;
      if(!byId()){filter='all';query='';chosen=id(data.positions.find(p=>p.reports.length)||data.positions[0]||{market:'',code:''})}
      overall();
      const host=find('#pf-candidates');
      if(window.BuyCandidates)window.BuyCandidates.mount(host,{
        held:data.positions.filter(p=>p.quantity>0).map(p=>p.code),
        onStock:code=>marketUI.show(code)
      });
    }catch(e){if(token!==runs)return;root.innerHTML=`<section class="card"><h2>暂时无法显示持仓</h2><p class="pf-empty" role="alert">${esc(e.message)}</p><div class="between">${retry}${archive}</div></section><section id="pf-candidates" class="card" aria-label="当前买入候选"></section>`;
      window.BuyCandidates?.mount(find('#pf-candidates'),{onStock:code=>marketUI.show(code)});
    }
  }
  return loadPortfolio;
})();
