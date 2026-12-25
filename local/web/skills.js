/* Library uses the same stock, history, dialog and API as the dashboard. */
const groups=['全部技能','公司研究','财报与数据','行业与主题','组合与跟踪','写作与评测'];
const glyphs={
 'investment-research':'M3 20V4m0 16h18M6 15l5-6 3 3 7-8m-6 0h6v6',
 'investment-research-lite': 'M14 2 4 14h7l-1 8 10-12h-7z',
 'investment-team':'M15 7a3 3 0 1 1-6 0 3 3 0 0 1 6 0M6 21v-3a6 6 0 0 1 12 0v3M3 5a3 3 0 1 1 0 6m0 3-2 3M21 5a3 3 0 1 0 0 6m0 3 2 3',
 'private-company-research':'M3 21h18M5 21V6l9-3v18m0-12h5v12M9 9h1m-1 4h1m-1 4h1',
 'management-deep-dive':'M14 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0M3 21a7 7 0 0 1 10-7m1 4 2.5 2.5L22 14',
 'investment-checklist':'M3 6l2 2 3-4m-5 9 2 2 3-4m-5 9 2 2 3-4M12 6h9m-9 7h9m-9 7h9',
 'earnings-review':paths.file,'earnings-team':paths.files,'financial-data':'M3 7h18l-4-4M21 17H3l4 4M10 12l2 2 4-5',
 'quality-screen':paths.shield,'news-pulse':'M2 12h5l3-8 4 16 3-8h5',
 'industry-research':'M8 3h8v5H8zM12 8v4M5 16v-4h14v4M2 16h6v5H2zM16 16h6v5h-6z',
 'industry-funnel':'M2 4h20l-8 9v6l-4 2v-8z','bottleneck-hunter':'M9 15l6-6m-3-2 2-2a4.3 4.3 0 1 1 6 6l-3 3m-10-4-3 3a4.3 4.3 0 0 0 6 6l2-2',
 'era-alpha':paths.spark,'income-investment':'M12 3v18m5-14q-2-3-7-2c-4 0-6 6 2 7s6 7 1 7q-5 0-7-3',
 'portfolio-review':paths.overview,'thesis-tracker':paths.history,'thesis-drift':'M6 3v13m0 0-4-4m4 4 4-4M18 21V8m0 0-4 4m4-4 4 4',
 'dyp-ask':'M5 4h14q2 0 2 2v10q0 2-2 2h-8l-6 4v-4q-2 0-2-2V6q0-2 2-2M7 9h10m-10 4h6',
 'deep-company-series':paths.book,'wechat-article':'M4 16 16 4l4 4L8 20l-5 1zM13 7l4 4m-3 10h7',
 'investment-memo-craft':'M3 5h10M3 10h7M3 15h5m4 2 7-7 3 3-7 7-4 1Z','eval-bench':paths.quality
};Object.assign(paths,glyphs);
let catalog=[],selectedGroup=0,term='',favorites=readLocal('pinned'),activeSkill=null,codexInstalled=false,skillEngine='local',skillTicket='',jobTimer=0,curJob='',runBlocked=false,skillEpoch=0;
const skillBy=k=>catalog.find(s=>s.id===k),logo=s=>`<span class="skillLogo g${groups.indexOf(s.group)}">${icon(s.id)}</span>`;
const skillButton=(a,t,cls='secondary')=>`<button type="button" class="${cls}" data-sact="${a}">${t}</button>`;
const skillEmpty=(t)=>`<div class="empty">${drawing}${esc(t)}</div>`;
let catalogRequest,deepSkills=[],researchProfile=null;
async function ensureSkillCatalog(){
 if(catalog.length)return catalog;
 if(!catalogRequest)catalogRequest=api('skills').then(async data=>{
  if(data.deep?.length&&typeof deepUI==='undefined')await new Promise((resolve,reject)=>{
    const js=document.createElement('script');js.src='/deep.js';js.onload=resolve;js.onerror=()=>reject(Error('深研模块未加载，请刷新页面。'));document.head.append(js);
  });
  catalog=data.items;codexInstalled=data.codex;deepSkills=data.deep||[];researchProfile=data.keyProfile||null;return catalog;
 }).finally(()=>{catalogRequest=null});
 return catalogRequest;
}
async function skillPage(){const epoch=++skillEpoch;try{
 if(!catalog.length){$('#skills').innerHTML='<section class="card waiting">加载技能目录…</section>';await ensureSkillCatalog()}
 if(epoch!==skillEpoch||page!=='skills')return;const s=skillBy(location.hash.split('/')[1]);if(s)openSkill(s);else libraryView()
 }catch(e){$('#skills').innerHTML=skillEmpty(e.message)}}
function libraryView(){activeSkill=null;$('#skills').innerHTML=`<div class="catalog-head"><div><h2>选择研究技能</h2><p>从公司研究到报告审阅，按任务选择工作流。 ${deepSkills.length?skillButton('deepJobs','深研进度与续研','link'):''}</p></div><div class="skillSearch">${icon('search')}<input type="search" id="skillQuery" placeholder="搜索技能、用途或英文名" value="${esc(term)}" aria-label="搜索技能"></div></div><div id="categories"></div><div id="skillGrid"></div>`;
 $('#skillQuery').oninput=e=>{term=e.target.value;paintCards()};paintCards()}
function paintCards(){const picks=[...groups,'已收藏'];const fit=(s,i)=>!i||(i===groups.length?favorites.includes(s.id):s.group===groups[i]);
 $('#categories').innerHTML=picks.map((t,i)=>`<button data-cat="${i}" aria-pressed="${i===selectedGroup}" class="${i===selectedGroup?'chosen':''}">${i===groups.length?icon('star'):''}${t}<small>${catalog.filter(s=>fit(s,i)).length}</small></button>`).join('');
 const list=catalog.filter(s=>fit(s,selectedGroup)&&[s.title,s.group,s.desc,s.id,s.goal].join(' ').toLowerCase().includes(term.toLowerCase().trim()));
 $('#skillGrid').innerHTML=list.map(s=>`<article class="card skillCard"><button class="openCard" data-open-skill="${s.id}"><span class="rowLogo">${logo(s)}<span class="catLabel">${s.group}${deepSkills.includes(s.id)?' · 深研':''}</span></span><strong>${esc(s.title)}</strong><span class="desc">${esc(s.desc)}</span><span class="cardbottom"><span>${s.id}</span>${icon('right')}</span></button><button class="bare pin ${favorites.includes(s.id)?'on':''}" data-pin="${s.id}" title="${favorites.includes(s.id)?'取消收藏':'收藏技能'}" aria-label="收藏 ${s.title}" aria-pressed="${favorites.includes(s.id)}">${icon('star')}</button></article>`).join('')||`<section class="card noSkills">${skillEmpty('没有匹配的技能')}${skillButton('reset','查看全部')}</section>`}
function inputField(f,holding=null){const id='inp-'+f.key,opt=f.kind==='doc';let html;const attrs=`id="${id}" data-field="${f.key}" ${f.required?'required':''} placeholder="${esc(f.example)}"`;
 if(f.kind==='select')html=`<select ${attrs}>${f.options.map(x=>`<option>${esc(x)}</option>`).join('')}</select>`;
 else if(opt||f.kind==='area')html=`<textarea ${attrs} maxlength="${opt?30000:2400}" rows="${opt?5:3}"></textarea>`;
 else html=`<input ${attrs} maxlength="${f.kind==='number'?30:160}" ${f.kind==='number'?'inputmode="decimal"':''}>`;
 return `<div class="skillField ${['stock','stocks','area','doc'].includes(f.kind)||f.key==='subject'?'wide':''}"><div class="fieldTitle"><label for="${id}">${esc(holding && !holding.isStock && f.kind==='stock'?'证券名称或代码':f.label)}${f.required?'<em> *</em>':''}</label>${opt?`<div class="imports"><button type="button" data-history-field="${f.key}">选历史研报</button><label for="upload-${f.key}">导入文本</label><input hidden type="file" id="upload-${f.key}" data-upload="${f.key}" accept=".txt,.md,.markdown"></div>`:f.kind==='stock'&&!holding&&stock?`<button type="button" class="link" data-sact="stock">带入${esc(stock.name)}</button>`:''}</div>${html}</div>`}
function openSkill(s,values=null,attach=false,holding=null){activeSkill=s;skillEngine='local';const allows=(!holding||holding.isStock)&&s.fields.some(f=>['stock','stocks'].includes(f.kind));
 const deepAvailable=deepSkills.includes(s.id)&&(!holding||holding.isStock);
 $('#skills').innerHTML=`<div class="skillCrumb">${holding?skillButton('portfolioBack',`<span class="backIcon">${icon('right')}</span> 返回持仓诊断`,'link'):skillButton('back',`<span class="backIcon">${icon('right')}</span> 全部技能`,'link')}<span>/</span>${holding?esc(holding.name+' '+holding.code):s.group}</div>
 <div class="skillLayout"><section class="card builder"><div class="skillName">${logo(s)}<div><h2>${s.title}</h2><small>${s.id}</small></div>${skillButton('source',icon('book')+'原版说明','link')}</div><p class="desc">${s.desc}</p>
 <form id="skillForm">${s.id==='investment-team'?strategyPanel():''}<div class="between formHeading"><h3>任务输入</h3><div class="tools">${skillButton('sample','填入示例','link')}${skillButton('clear','清空','link')}</div></div><div class="skillFields">${s.fields.map(f=>inputField(f,holding)).join('')}</div>
 ${allows?`<div class="publicPanel"><div class="between"><label class="optin"><input type="checkbox" id="attach">自动附加最新行情及财务数据</label><button type="button" class="link" id="publicPreview" hidden>预览公开数据</button></div><small id="publicStatus" role="status"></small><small>最新定期报告 · 近五年年报 · 滚动 PE 与历史分位 · 双源核对。最多 8 家，多个简称或代码用逗号分隔。预览不调用模型。行情与报表可能缓存，使用前请核对日期。</small><div id="publicOutput" hidden></div></div>`:''}
 <div id="engineExtra"></div><div class="notice" id="skillWarn" role="alert" hidden></div></form></section>
 <div class="stack skillTools"><section class="card"><h2>${icon('sliders')}执行方式</h2><div class="skillEngines">${[['local','本地工作底稿','规则计算与清单，不调用模型','cpu'],...(deepAvailable?[['deep','DeepSeek 深度投研','原版技能 · 联网取证 · 多阶段审阅','whale']]:[]),['deepseek','DeepSeek 辅助','仅分析独立填写的脱敏摘要','whale'],['codex','Codex 原版技能','读取完整技能，按原流程研究','spark']].map(([id,title,desc,im])=>`<button class="mode" data-sengine="${id}" type="button"><span class="micon">${icon(im)}</span><span><strong>${title}</strong><small>${desc}</small></span><span class="radio"></span></button>`).join('')}</div><p id="skillEngineNote"></p><button class="primary generate" type="submit" form="skillForm" id="skillSubmit"></button></section>
 <section class="card steps"><h2>${icon('investment-checklist')}研究流程</h2><ol>${s.steps.map(t=>`<li>${esc(t)}</li>`).join('')}</ol><p>${esc(s.goal)}</p></section></div></div>`;
 $('#engineExtra').innerHTML=`${deepAvailable?deepUI.panel(s):''}<div id="dsExtra" hidden><h3>单独发给 DeepSeek 的内容</h3><p class="subtle">上面的公司名、持仓、材料和文件不会自动发送。只填有权分享的匿名摘要或虚构示例，不填个人信息、账号、原文或密钥。</p>${allows?skillButton('ratios','从简称或代码生成脱敏年报摘要','link makeBrief'):''}<textarea rows="5" id="dsBrief" maxlength="3500" aria-label="脱敏摘要" placeholder="例如：甲公司收入同比增长 8%，经营现金流同比下降 12%，请列出需核实的因素。"></textarea></div><div id="codexExtra" hidden>${s.id==='portfolio-review'?'<p class="notice">组合复盘不启用联网检索。请用代号代替真实持仓，或选择本地计算。</p>':'<label class="optin"><input type="checkbox" id="enableSearch" checked>允许 Codex 就公开信息联网检索</label>'}<p class="subtle">Codex 将收到完整技能说明、已填写的表单及所选材料，按本机配置的服务及模型计费。只读、单模型分视角，不启动子代理、不写入项目、不对外发布；未执行的核验须另行完成。</p></div>`;
 if(values){for(const [k,v] of Object.entries(values)){const el=document.getElementById('inp-'+k);if(el)el.value=s.id==='investment-team'&&k==='focus'?v.replace(strategyPrompt,'').trim():v}}
 else if(stock&&s.fields.some(f=>f.kind==='stock')){$('#inp-subject').value=stock.name+' '+stock.code;attach=true}
 if(allows)setupPublicData(s);if(s.id==='investment-team'&&values?.focus?.includes(strategyPrompt))$('#strategySwitch').checked=true;$('#skillForm').onsubmit=e=>{e.preventDefault();prepareSkill()};switchEngine('local');window.scrollTo(0,0)}
function switchEngine(which){skillEngine=which;
 const strategy=$('#strategySwitch');if(strategy&&!strategy.dataset.manual)strategy.checked=['codex','deep'].includes(which);
 const local=which==='local',ds=which==='deepseek',deep=which==='deep';
 const unavailable=ds?!canAI:which==='codex'&&!codexInstalled;
 if($('#deepOptions')){$('#deepOptions').hidden=!deep;$('#deepBudget').disabled=!deep}
 $$('[data-sengine]').forEach(n=>{const selected=n.dataset.sengine===which;n.classList.toggle('active',selected);n.setAttribute('aria-pressed',selected)});
 $('#dsExtra').hidden=!ds;$('#codexExtra').hidden=which!=='codex';$('#dsBrief').required=ds;syncStrategy();$('#skillWarn').hidden=true;
 $('#skillEngineNote').textContent=unavailable?'未发现对应的本机工具，请切换执行方式。':deep?'先核对完整任务与费用。预览只读取公开金融数据，不调用付费接口。':local?'输入和导入材料随底稿保存在本机，可到研报历史删除。该模式不生成完整模型研报。':ds?'一次调用，输出上限 1,800 tokens。先填写脱敏摘要，确认后才计费。':'先核对完整请求，确认后才会使用模型额度。复杂研究可能需要数分钟。';
 $('#skillSubmit').disabled=unavailable||runBlocked;$('#skillSubmit').innerHTML=icon(local?'file':'spark')+(local?'生成工作底稿':deep?'预览深度投研':ds?'预览 DeepSeek 请求':'预览 Codex 任务')}
function resetForm(sample){const s=activeSkill;if($('#strategySwitch')){$('#strategySwitch').checked=false;syncStrategy()}if($('#deepDocs'))$('#deepDocs').checked=false;for(const f of s.fields){let el=$('#inp-'+f.key);el.value=sample?f.example:f.options[0]||'';delete el.dataset.code;delete el.dataset.created}$('#attach')?.syncData();$('#dsBrief').value='';$('#skillWarn').hidden=true}
function formWarning(t){const note=$('#skillWarn');if(!note)return toast(t);note.textContent=t;note.hidden=false;note.scrollIntoView({block:'nearest'})}
function skillPayload(){
 const values=Object.fromEntries($$('[data-field]').map(el=>[el.dataset.field,el.value.trim()]));
 let brief=skillEngine==='deepseek'?$('#dsBrief').value.trim():'';
 if(activeSkill.id==='investment-team'){
  const enabled=$('#strategySwitch').checked;
  if(enabled&&skillEngine==='deepseek'&&brief)brief+='\n'+strategyPrompt;
  if(enabled&&['codex','deep'].includes(skillEngine))values.focus=[values.focus,strategyPrompt].filter(Boolean).join(' ');
 }
 if(skillEngine==='deep')return {values,skill:activeSkill.id,engine:'deep',web:true,attach:!!$('#attach')?.checked,
   budget:$('#deepBudget').value,shareDocs:$('#deepDocs').checked,brief:''};
 return {values,skill:activeSkill.id,engine:skillEngine,attach:!!$('#attach')?.checked,brief,web:skillEngine==='codex'&&!!$('#enableSearch')?.checked}
}
async function prepareSkill(){if(runBlocked)return;
 const previous=$('#taskBar');
 if(previous?.classList.contains('failed')&&curJob){
  sessionStorage.setItem('lastDone',curJob);curJob='';previous.hidden=true;
 }
 const form=$('#skillForm'),box=$('#attach');
 if(box){const original=box.currentText();await box.waitData();if(runBlocked||!form.isConnected||page!=='skills'||original!==box.currentText())return}
 const payload=skillPayload(),s=activeSkill;
 if(s.id==='investment-team'&&payload.values.focus.length>160+strategyPrompt.length+1)return formWarning('已套用表格模板，请缩短重点问题或把详细要求写入研究资料。');if(payload.brief.length>3500)return formWarning('请缩短脱敏摘要以留出模板空间。');
 if(s.id==='thesis-drift'){const a=$('#inp-base').dataset,b=$('#inp-text').dataset;if(a.code&&b.code&&a.code!==b.code)return formWarning('两份报告的股票代码不一致，请核对。');if(a.created&&b.created&&a.created>b.created)return formWarning('旧版报告时间晚于新版，请调换顺序。')}
 $('#skillWarn').hidden=true;runBlocked=true;const submit=$('#skillSubmit');submit.disabled=true;submit.textContent='正在整理资料…';
 try{const data=await api('skills/prepare',payload);if(data.report){report(data.report);return}
 if(data.engine==='deep'){
   if(!form.isConnected||page!=='skills'||skillEngine!=='deep'||JSON.stringify(payload)!==JSON.stringify(skillPayload())){
     await api('skills/discard',{ticket:data.ticket});return toast('输入已改变，请重新预览。')
   }
   return deepUI.show(data)
 }
 const ds=data.engine==='deepseek';skillTicket=data.ticket;
 modal('核对'+(ds?' DeepSeek ':' Codex ')+'请求',`<div class="notice">${esc(data.name)} · ${esc(data.title)}<br>${ds?'仅发送以下提示和独立脱敏摘要，按量付费。原始表单及材料随报告保存在本机。不发送上方其他输入。':'将通过 Codex CLI 把以下完整任务发送至 '+esc(data.route?.label||'本机配置的服务')+'，模型：'+esc(data.route?.model||'默认模型')+'。按所选服务计费。'+(data.web?'已允许公开信息检索。':'未开启在线检索。')}预览有效期 5 分钟。</div>${ds?`<p>${esc(data.preview.model)} · 输出上限 ${data.preview.max_tokens} tokens</p>`:''}${data.preview.messages.map(m=>`<h3>${m.role==='system'?'系统提示':'请求正文'}</h3><pre class="requestText">${esc(m.content)}</pre>`).join('')}<p class="subtle">请先确认有权发送这些材料。结果自动保存至本机，模型结论需核验。</p>`,skillButton('cancel','取消')+skillButton('run',ds?'确认付费调用一次':'确认执行（使用模型额度）','primary'))
 }catch(e){formWarning(e.message)}finally{runBlocked=false;if($('#skillSubmit'))switchButton()}}
function switchButton(){const x=$('#skillWarn'),msg=x.textContent,wasHidden=x.hidden;switchEngine(skillEngine);x.textContent=msg;x.hidden=wasHidden}
function skillPlain(r){return `${r.name} · ${r.mode}\n${r.created}　${r.engine}\n\n`+(r.tierNote?r.tierNote+'\n\n':'')+(r.valuationNote?r.valuationNote+'\n\n':'')+r.parts.map(([a,b])=>`${a}\n${b}`).join('\n\n')+'\n\n仅供研究，需核对原始资料。'}
function skillDownload(r){const a=document.createElement('a');a.href=URL.createObjectURL(new Blob(['\ufeff',skillPlain(r)],{type:'text/plain;charset=utf-8'}));a.download=`${r.skill}-${r.created.replace(/[-: ]/g,'')}.txt`;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000)}
function showHistoryChoices(field){modal('选择本机研报',`<input class="listSearch" id="pickReportQuery" placeholder="查找报告标题、公司或技能"><div id="pickReports"></div>`,skillButton('cancel','取消'));
 function render(){let q=$('#pickReportQuery').value.toLowerCase().trim();$('#pickReports').innerHTML=historyRows.filter(h=>Object.values(h).join(' ').toLowerCase().includes(q)).map(h=>`<button class="reportRow" data-load-to="${field}" data-rid="${h.id}">${icon('file')}<span>${esc(h.name)} · ${esc(h.mode)}<small>${esc(h.created)}　${esc(h.engine)}</small></span>${icon('right')}</button>`).join('')||skillEmpty('没有找到报告，可直接粘贴或导入文本')}
 $('#pickReportQuery').oninput=render;render()}
function assignDoc(el,value,meta={}){if($('#deepDocs'))$('#deepDocs').checked=false;if(value.length>30000)throw Error('资料超过 30,000 字，请截取关键段落后粘贴。');el.value=value;el.dataset.code=meta.code||'';el.dataset.created=meta.created||'';el.focus()}
async function checkJobs(){clearTimeout(jobTimer);try{const jobs=await api('skills/jobs');let j=jobs.find(i=>i.status==='running')||jobs.find(i=>i.id===curJob)||jobs.find(i=>i.start*1000>Date.now()-300000&&i.id!==sessionStorage.getItem('lastDone'));
 const bar=$('#taskBar');bar.hidden=!j;if(!j)return;curJob=j.id;let pending=j.status==='running';bar.className=pending?'running':j.status;
 if(j.stages){await ensureSkillCatalog();deepUI.banner(bar,j)}else bar.innerHTML=`<span>${icon(pending?'history':j.error?'help':'file')}<strong>${esc(j.engine)} · ${esc(j.title)}</strong>　${esc(j.name)}　${pending?'正在研究，可继续浏览':j.error?'上次执行失败：'+esc(j.error):'报告已保存'}</span><div>${j.report?`<a class="link" href="${reportUrl(j.report)}">打开报告</a>`:''}${pending?'':skillButton('dismiss',icon('close'),'bare')}</div>`;
 if(pending)jobTimer=setTimeout(checkJobs,2500);else if(j.report)await historyLoad()
 }catch(e){if(curJob){$('#taskBar').hidden=false;$('#taskBar').textContent='暂时无法查询任务状态，请查看研报历史，不要重复提交。'}}}
function gotoSkill(id,values=null,attach=false,holding=null){
 const s=skillBy(id);if(!s)return toast('技能暂不可用，请刷新技能库。');
 const hash='#skills/'+id;
 if(location.hash!==hash)history.pushState(null,'',hash);
 // The caller has already loaded the catalog. Render once, with the selected subject.
 if(page!=='skills')goPage('skills',true);
 openSkill(s,values,attach,holding);
}
window.addEventListener('popstate',()=>{if(page==='reader')return;if(dialog.open)dialog.close();if(location.hash==='#market')goPage('market');else if(location.hash==='#settings')goPage('settings');else if(location.hash==='#portfolio')goPage('portfolio');else if(location.hash.startsWith('#skills'))goPage('skills');else if(page==='skills'||page==='portfolio'){if(!stock&&!loading)load(recent[0]?.code||'600519');else goPage('home')}});
dialog.addEventListener('close',()=>{if(skillTicket){const ticket=skillTicket;skillTicket='';api('skills/discard',{ticket}).catch(()=>{})}});
document.addEventListener('input',e=>{const d=e.target.dataset;if(d.field){if($('#deepDocs'))$('#deepDocs').checked=false;delete d.created;delete d.code;}});
document.addEventListener('change',async e=>{const el=e.target;if(!el.dataset.upload||!el.files.length)return;const file=el.files[0];el.value='';try{if(file.size>130000||!(/\.(md|txt|markdown)$/i.test(file.name)))throw Error('请导入 UTF-8 格式的 .md 或 .txt 文件，最大 130 KB。');assignDoc($('#inp-'+el.dataset.upload),new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer()))}catch(err){formWarning(err.message)}});
document.addEventListener('click',async e=>{const b=e.target.closest('button');if(!b||b.disabled)return;const d=b.dataset;try{
 if(d.cat!==undefined){selectedGroup=+d.cat;paintCards()}
 if(d.openSkill)gotoSkill(d.openSkill);
 if(d.pin){favorites=favorites.includes(d.pin)?favorites.filter(k=>k!==d.pin):[...favorites,d.pin];save('pinned',favorites);paintCards()}
 if(d.sengine)switchEngine(d.sengine);
 if(d.historyField){await historyLoad();showHistoryChoices(d.historyField)}
 if(d.loadTo){const r=await api('report?id='+d.rid),el=$('#inp-'+d.loadTo);let txt=skillPlain(r);if(r.quality&&txt.length>30000){txt=skillPlain({...r,parts:r.parts.slice(0,1)});toast('完整研报较长，仅带入终稿，不包含过程记录。')}if(txt.length>30000)throw Error('研报超过 30,000 字，请先导出再截取所需段落。');dialog.close();assignDoc(el,txt,r)}
 switch(d.sact){
 case 'reset':selectedGroup=0;term='';libraryView();break;
 case 'portfolioBack':history.back();break;
 case 'back':history.replaceState(null,'','#skills');libraryView();window.scrollTo(0,0);break;
 case 'strategy':{const opt=$('#strategySwitch');opt.dataset.manual='1';opt.checked=!opt.checked;if(opt.checked&&skillEngine==='local')switchEngine(codexInstalled?'codex':'deepseek');syncStrategy();break}
 case 'ratios':{
 const x=$('#dsBrief');if(x.value.trim())return formWarning('为避免覆盖，请先清空脱敏摘要，再重新生成。');b.disabled=true;b.textContent='正在获取公开年报…';
 try{let req=skillPayload();const data=await api('skills/brief',{skill:req.skill,subject:req.values.subject,candidates:req.values.candidates,period:req.values.period});if(!x.value.trim()){x.value=data.brief;x.focus();$('#skillWarn').hidden=true}}
 finally{b.disabled=false;b.textContent='从简称或代码生成脱敏年报摘要'}break}
 case 'sample':resetForm(true);break;case 'clear':resetForm(false);break;
 case 'stock':$('#inp-subject').value=stock.name+' '+stock.code;$('#attach').syncData();break;
 case 'source':{const s=activeSkill,r=await api('skills/source?id='+s.id);modal(s.title+' · 原版技能说明',`<small>codex-skills/${s.id}/SKILL.md · 只读参考</small><pre class="sourceText">${esc(r.text)}</pre>`);break}
 case 'cancel':dialog.close();break;
 case 'dismiss':sessionStorage.setItem('lastDone',curJob);curJob='';$('#taskBar').hidden=true;break;
 case 'deepJobs':await deepUI.jobs();break;
 case 'deepResume':deepUI.resume(d);break;
 case 'deepPreview':await deepUI.resumePreview(b);break;
 case 'run':{const ticket=skillTicket;if(!ticket)return;b.disabled=true;skillTicket='';let r=await api('skills/run',{ticket,ack:b.id==='deepRun'&&!!$('#deepAck')?.checked});curJob=r.job;dialog.close();window.scrollTo(0,0);await checkJobs();break}
 case 'export':skillDownload(opened);break;
 case 'again':{const r=opened;dialog.close();await ensureSkillCatalog();gotoSkill(r.skill,r.values,r.attach);break}
 }
 }catch(err){if(dialog.open)modal('操作未完成',esc(err.message));else toast(err.message)}});

const strategyPrompt='报告开头输出标准 Markdown 表格，表头为 | 策略 | 建议 | 价格区间 |。固定三行：激进型、稳健型、保守型。各给出触发条件或观望理由，注明日期、每股或每ADS币种、估值假设、区间算法和失效条件。证据不足填“—”并说明，勿照搬示例或指定个人仓位。';
function strategyPanel(){return `<section class="stratPanel"><div class="between"><strong>README · 三档策略表</strong><input hidden type="checkbox" id="strategySwitch"><button type="button" data-sact="strategy" id="applyStrategy" class="secondary" aria-pressed="false">套用三档策略表</button></div><p id="stratHint" class="subtle"></p><details><summary>查看 README 原例（非实时数据）</summary>${skillRichText('| 策略 | 建议 | 价格区间 |\n|---|---|---|\n| 激进型 | 当前价位可建仓20% | $95-105 |\n| 稳健型 | 等回购政策明确后建仓 | $85-95 |\n| 保守型 | 不符合10年确定性标准，观望 | — |')}<p class="subtle">仅展示 README 中的拼多多示例，不会将此价格或仓位写入模型请求。</p></details></section>`}
function syncStrategy(){
 const toggle=$('#strategySwitch');if(!toggle)return;
 const on=toggle.checked,btn=$('#applyStrategy');btn.setAttribute('aria-pressed',String(on));btn.textContent=on?'已套用 · 取消':'套用三档策略表';
 const space=on?strategyPrompt.length+1:0;
 $('#inp-focus').maxLength=160;$('#dsBrief').maxLength=3500-(skillEngine==='deepseek'?space:0);
 $('#stratHint').textContent=!on?'让模型按激进型、稳健型、保守型给出判断和估值区间。套用只调整输出要求，不发起调用。':skillEngine==='local'?'本地只生成底稿，请切换到 Codex 或 DeepSeek 生成三档表。':['codex','deep'].includes(skillEngine)?'已要求模型在报告开头给出三档策略表，可随时取消。价格依据不足时保留空项。':'请在下方脱敏摘要中提供每股收益、合理估值倍数区间、币种和日期。仅有增长率时，模型可能无法给出价格。';
}
function skillRichText(value){
 const lines=String(value).replace(/\r\n?/g,'\n').split('\n'),out=[],buf=[];
 const inline=x=>esc(x).replace(/\*\*([^*\n]+)\*\*/g,'<strong>$1</strong>');
 const split=x=>{let line=(x||'').trim().replace(/^>\s?/,'').replace(/^[|｜]/,'').replace(/[|｜]$/,'');return line.split(/(?<!\\)[|｜]/).map(s=>s.trim().replace(/\\\|/g,'|'))};
 const flush=()=>{if(buf.length){const text=buf.join('\n').trim();if(text)out.push('<p class="skillText">'+inline(text)+'</p>');buf.length=0}};
 for(let i=0;i<lines.length;){let head=split(lines[i]),sep=split(lines[i+1]);
  if(head.length<2||sep.length!==head.length||!sep.every(c=>/^:?-{2,}:?$/.test(c))){buf.push(lines[i++]);continue}
  let rows=[],j=i+2;while(j<lines.length){const cells=split(lines[j]);if(cells.length!==head.length)break;rows.push(cells);j++}
  if(!rows.length){buf.push(lines[i++]);continue}flush();
  const row=(cells,tag)=>'<tr>'+cells.map(c=>`<${tag}>${inline(c)}</${tag}>`).join('')+'</tr>';
  out.push(`<div class="datawrap richTable"><table><thead>${row(head,'th')}</thead><tbody>${rows.map(r=>row(r,'td')).join('')}</tbody></table></div>`);i=j;
 }flush();return out.join('');
}


// Only the stock field goes to the local matcher; neither notes nor attachments are searched.
function setupPublicData(s){
 const box=$('#attach'),field=s.fields.find(f=>['stock','stocks'].includes(f.kind));
 if(!box||!field)return;
 const input=$('#inp-'+field.key),status=$('#publicStatus'),preview=$('#publicPreview'),output=$('#publicOutput');
 let manual=false,version=0,timer,pending=Promise.resolve(),ready=false;
 function visibility(){preview.hidden=!box.checked||!ready;output.hidden=!box.checked||!ready||!output.childElementCount}
 box.onchange=()=>{manual=true;visibility()};
 function update(immediate=false){
  clearTimeout(timer);const v=++version,text=input.value.trim();ready=false;output.replaceChildren();status.classList.remove('caution');
  if(!manual)box.checked=false;visibility();preview.disabled=false;preview.textContent='预览公开数据';
  status.textContent=text?'正在核对沪深 A 股名录…':'输入沪深 A 股简称或六位代码，识别后自动勾选。';
  if(!text){pending=Promise.resolve();return pending}
  const run=async()=>{
   try{
    const res=await api('skills/resolve',{text});if(v!==version||!box.isConnected)return;
    const tooMany=res.items.length>8;
    ready=res.items.length>0&&!res.missing.length&&!tooMany;
    const matched=res.items.map(i=>i.name+' '+i.code).join('、');
    status.classList.toggle('caution',!ready||!!res.notice);
    status.textContent=[res.notice,matched?'已识别：'+matched:'',tooMany?'超过 8 家，请分批。':'',res.missing.length?'未完整匹配，请核对简称和代码；也可不附加数据。':''].filter(Boolean).join(' ');
    if(!manual)box.checked=ready||tooMany||!!(res.items.length&&res.missing.length);
   }catch(e){if(v===version){status.textContent='名录核对失败，可重试或取消附加。';status.classList.add('caution')}}
   if(v===version)visibility();
  };
  if(immediate)pending=run();else timer=setTimeout(()=>{timer=null;pending=run()},320);
  return pending;
 }
 input.addEventListener('input',()=>{if(!input.value.trim())manual=false;update()});
 box.syncData=()=>{manual=false;return update(true)};
 box.currentText=()=>input.value;
 box.waitData=()=>timer?update(true):pending;
 preview.onclick=async()=>{
  const v=version;preview.disabled=true;preview.textContent='读取中…';
  try{
   const result=await api('skills/public-data',{skill:s.id,values:{[field.key]:input.value.trim()}});
   if(v!==version||!box.isConnected)return;
   output.innerHTML=result.parts.map(([name,body],i)=>{
    const lines=body.split('\n'),table=lines.filter(l=>l.startsWith('|'));
    const content=lines.filter(l=>!l.startsWith('|')).map((line,j)=>{
     const caution=/待核|未核验|不同步|未取得|较旧|不足连续|缺失|暂缺|超过 1%/.test(line);
     const heading=/^(最新可得定期报告|同报告期核对|近五年财务指标)/.test(line);
     const cls=caution?'caution':heading?'pubHeading':j===0||line.startsWith('不同平台')?'pubDate':'';
     return `<p class="${cls}">${esc(line)}</p>`+(line.startsWith('近五年财务指标')?skillRichText(table.join('\n')):'');
    }).join('');
    return `<details ${i?'':'open'}><summary>${esc(name)}</summary>${content}</details>`;
   }).join('');
  }catch(e){if(v===version)output.innerHTML=`<p class="caution">${esc(e.message)}</p>`}
  finally{if(v===version){preview.textContent='预览公开数据';preview.disabled=false;visibility()}}
 };
 update(true);
}
