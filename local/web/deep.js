'use strict';
// Research uses the same single-use preview ticket and paid-job lock as the other engines.
const deepUI=(()=>{
  const setup='未检测到 DeepSeek 配置。请前往「密钥与计费」设置平台，然后重新预览。请勿在聊天中填写密钥。';
  const profileNote=profile=>profile==='custom'?'已选择第三方模型。请在预览中核对目标平台及独立搜索费用。':profile==='assistant'?'密钥来源：复用 DeepSeek 辅助 · 共用账户余额，未验证额度。':profile==='dedicated'?'密钥来源：深研专用 · 未验证额度。':setup;
  const checks=items=>Object.entries(items).map(([k,v])=>`<span class="${v?'ok':'gap'}">${v?'✓':'待核'} ${esc(k)}</span>`).join('');
  const cost=u=>`¥${esc(u.estimated)} / ¥${esc(u.budget)} · ${esc(u.total_tokens)} tokens${u.uncertain?' · 含 '+esc(u.uncertain)+' 笔未知费用预留':''}`;
  const section=(name,body)=>`<details class="deep-fold"><summary>${esc(name)}</summary>${body}</details>`;
  const raw=x=>`<pre class="requestText">${esc(x)}</pre>`;
  function panel(s){
    const roles=s.id.startsWith('thesis-')?'双视角核对':s.id==='earnings-team'?'四视角并行、编辑与读者评审':'四视角并行研究';
    return `<section id="deepOptions" hidden>
     <div class="between"><h3>DeepSeek 深度投研</h3><small>原版 Skill · 多阶段</small></div>
     <p>公开搜索与公告原文 → ${roles} → 汇总与抽检</p>
     <div class="deep-budget"><label for="deepBudget">累计预算上限（元）</label><input type="number" id="deepBudget" min="0.01" max="100" step="0.01" value="3.00" disabled></div>
     <p class="subtle">仅限单家沪深北 A 股。必须检索并读取公告，缺失会暂停。不会从账户自动带入持仓。按较高费率预留，按请求开始时的北京时间估费。</p>
     <label class="optin"><input type="checkbox" id="deepDocs">允许发送我填写或选取的公开材料（未勾选时，有材料将停止预览）</label>
     <p class="subtle">预览会显示待发送的表单、原版技能方法及公开数据。请删除个人信息、持仓和未公开资料。</p>
     <small id="deepProfile" class="${researchProfile?'':'deep-warning'}">${profileNote(researchProfile)}</small>
     <button type="button" class="link" data-sact="deepJobs">查看研究进度与断点</button></section>`;
  }
  function show(data){
    skillTicket=data.ticket;
    researchProfile=data.keyProfile||null;
    const note=$('#deepProfile');
    if(note){note.textContent=profileNote(researchProfile);note.classList.toggle('deep-warning',!researchProfile)}
    const u=data.usage;
    const header=`<div class="deep-preview"><h3>${esc(data.name)} · ${esc(data.title)}</h3>
      <p>${esc(data.model)} · 原版方法 ${esc(data.method)} · 模型请求发往 ${esc(data.route)}。 ${data.tools?'搜索与抓取使用 DeepSeek 官方 API'+(data.toolProfile==='assistant'?'（辅助密钥）':data.toolProfile==='dedicated'?'（专用密钥）':''):'本轮无需付费检索'}</p>
      ${data.ready?'<p>'+profileNote(data.keyProfile)+' 本机解密检查通过，尚未验证平台服务。</p>':''}
      <div class="deep-counters"><div>付费搜索 / 抓取上限<b>${data.tools} 次</b></div><div>模型调用<b>${data.remaining} 次</b></div><div>本轮保守估费<b>¥${esc(data.estimate)}</b></div></div>
      <p>累计估费 / 上限：${cost(u)}</p>
      ${u.filingSource?'<p class="deep-source">✓ '+esc(u.filingSource)+'，无需再付费抓取这份公告。</p>':''}
        ${u.localData?'<p class="deep-source">历史财报优先读取 '+esc(u.annualSource)+'，本机计算后只发送摘要。最新行情、重大公告及交叉核验继续联网。</p>':''}
      <p class="subtle">${esc(data.tariff)}。每次发出前预留费用，预计超限即暂停；网络中断可能已计费，不自动重试。实际以平台账单为准，预览 5 分钟有效。</p>
      ${+u.estimated + +data.estimate>+u.budget?'<p class="deep-warning">预计费用可能超过预算，建议先调高上限再预览。</p>':''}
      <div class="deep-checks">${checks(data.checks)}</div>
      <h3>本轮发送计划</h3>
      <p>${data.resume&&data.tools===0?'已保留全部检索结果和公告，本轮不再搜索或抓取。':'优先从巨潮资讯直接读取公开 PDF，不收取 Fetch 费用。'}检索结果、公告节选及前序角色输出会用于后续分析。</p>
      <p class="subtle">${data.keyProfile==='custom'?'第三方平台使用默认推理设置。':'深度思考已开启。'}每步上限包含思考和正文，按实际用量计费。单次模型调用最多等待 10 分钟。${data.resume?'未完成的阶段将重新生成。':''}</p>
      ${data.queries.map(q=>`<div class="deep-query">${esc(q)}</div>`).join('')}
      ${data.tasks.map(t=>section(t.title+' · 最多 '+Number(t.limit).toLocaleString('en-US')+' tokens',raw(t.instruction))).join('')}
      ${data.prior?section('已保留的证据与阶段成果',raw(data.prior)):''}
      ${section('核对完整输入、原版方法、表单及公开数据',data.preview.messages.map(m=>raw(m.content)).join(''))}
      ${data.ready?'<label class="optin deep-confirm"><input id="deepAck" type="checkbox">我已核对发送范围，授权按此计划联网及付费调用，不含自动重试。</label>':'<p class="deep-warning">'+esc(data.localError||setup)+'</p>'}</div>`;
    modal(data.resume?'续研预览':'深度投研预览',header,skillButton('cancel','取消')+
     (data.ready?'<button type="button" disabled id="deepRun" data-sact="run" class="primary">确认付费执行</button>':''));
    if(data.ready)$('#deepAck').onchange=e=>$('#deepRun').disabled=!e.target.checked;
  }
  function status(j){
    const u=j.usage,failed=j.status==='failed',busy=j.status==='running';
    const ok=j.stages.filter(i=>i.status==='done').length;
    const active=j.stages.filter(i=>i.status==='running').map(i=>i.title).join('、');
    const errors=new Map();
    for(const x of j.stages.filter(x=>x.error))errors.set(x.error,[...(errors.get(x.error)||[]),x.title]);
    return `<section class="deep-job"><div class="between"><strong>${esc(j.name)} · ${esc(j.title)}</strong><b>${ok} / ${j.stages.length}</b></div>
     ${j.firstRequest?'<small>首次请求 '+esc(j.firstRequest.replace('T',' '))+'</small>':''}
     <progress max="${j.stages.length}" value="${ok}"></progress>
     <p>${esc(j.error||active||j.quality||(busy?'正在整理证据…':'已暂停'))}</p>
     <div class="deep-checks">${j.stages.map(x=>`<span class="${x.status==='done'?'ok':x.status==='failed'?'gap':x.status==='running'?'running':'deep-pending'}">${esc(x.title)} · ${({done:'完成',running:'进行中',failed:'失败',waiting:'待办'})[x.status]}</span>`).join('')}</div>
     <small>成功检索 ${u.searches} · ${u.filingSource?esc(u.filingSource):'成功抓取 '+u.fetches} · ${cost(u)}</small>
     ${[...errors].map(([error,titles])=>`<p>${esc(titles.join('、')+'：'+error)}</p>`).join('')}
     <div class="deep-actions">${j.report?`<a class="link" href="${reportUrl(j.report)}">打开研报</a>`:''}
     ${failed?`<button class="secondary" data-sact="deepResume" data-job="${esc(j.id)}" data-filing="${j.stages[1]?.status}" data-budget="${esc(u.budget)}">从断点继续</button>`:''}</div>
     </section>`;
  }
  function banner(bar,j){
    bar.innerHTML=status(j)+(j.status==='running'?'':skillButton('dismiss',icon('close'),'bare'));
  }
  async function jobs(){
    const list=(await api('skills/jobs')).filter(j=>j.stages);
    modal('深度投研任务',list.map(status).join('')||'<p>暂无深度投研任务。已完成的报告请到研报历史查看。</p>',
      skillButton('cancel','关闭')+skillButton('deepJobs','刷新进度'));
  }
  function resume(d){
    modal('从断点继续',`<p>仅补做未完成的阶段。若上次超时，可能已计费；本次需再次确认。跨日请新建研究。</p>
      <label>单份累计预算（元） <input id="deepNextBudget" type="number" min="0.01" max="100" step="0.01" value="${esc(d.budget)}"></label>
      <p class="subtle">${d.filing==='done'?'已保留公告原文和已完成的搜索。':'预览时会核对 A 股代码和报告期。若搜索结果不匹配，系统会直接查询巨潮资讯 A 股目录。'}预览不调用付费接口。</p>
      ${d.filing==='failed'?'<label class="optin deep-confirm"><input type="checkbox" id="deepNextSource">跳过首条候选，若无其他候选则在确认后重新付费检索。通常留空即可。</label>':''}`,
      skillButton('cancel','取消')+`<button class="primary" data-sact="deepPreview" data-job="${esc(d.job)}">预览续研</button>`);
  }
  async function resumePreview(button){
    button.disabled=true;
    button.textContent='正在核对资料…';
    try{
      const data=await api('skills/resume',{run:button.dataset.job,budget:$('#deepNextBudget').value,nextSource:!!$('#deepNextSource')?.checked});
      if(dialog.open&&button.isConnected)show(data);else await api('skills/discard',{ticket:data.ticket});
    }finally{button.disabled=false;button.textContent='预览续研'}
  }
  return {panel,show,banner,jobs,resume,resumePreview};
})();
