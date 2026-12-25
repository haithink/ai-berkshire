'use strict';
async function settingsPage(){
 const root=$('#settings');
 const call=(action,more={})=>api('model-settings',{action,...more});
 if(root.dataset.busy==='1')return;
 root.innerHTML='<div class="card">读取本机设置…</div>';
 let data;
 try{data=await call('status')}catch(e){root.textContent=e.message;return}
 let pending=null;
 const node=id=>root.querySelector('#ms'+id);
 const official=()=>data.official==='assistant'?'复用 DeepSeek 辅助':data.official==='dedicated'?'深研专用密钥':'未配置';
 function clock(){
   const d=new Date(Date.now()+8*3600000),h=d.getUTCHours(),w=d.getUTCDay();
   const peak=w>=1&&w<=5&&((h>=9&&h<12)||(h>=14&&h<18));
   node('Time').textContent='北京时间 '+d.toISOString().slice(11,16)+'  ·  '+(peak?'高峰时段':'空闲时段');
   for(const band of ['off','peak'])node(band).classList.toggle('msCurrent',(band==='peak')===peak);
 }
 function form(){
   const c=data.custom,active=data.active==='custom';
   root.innerHTML=`
   <section class="card msSummary"><div><span class="msTag">当前深研模型</span>
   <h2>${icon('whale')}${active?esc(c.model):'DeepSeek 官方 · Flash'}</h2>
   <p>${active?esc(c.base)+' · 本机已加密':official()+' · api.deepseek.com'}</p></div>
   <div class="msRight"><strong id="msTime"></strong><button class="primary" id="msTest">测试连接</button>${c?'<button class="secondary" id="msSwitch">'+(active?'切回官方模型':'启用已保存的第三方模型')+'</button>':''}</div></section>
   <section class="card msConnection"><h2>${icon('shield')}连接测试</h2>
    <p>测试当前已保存的模型，发送一次「Reply exactly OK.」，最多输出 64 tokens。可能产生少量费用，按当前时段费率估算。官方搜索权限需另外验证。</p>
    <div id="msTestResult" role="status" aria-live="polite"></div></section>
   <div class="msColumns">
    <section class="card"><h2>${icon('sliders')}第三方模型</h2>
     <p>用于技能库的 DeepSeek 深度投研。首页和「DeepSeek 辅助」继续使用原账户。</p>
     <button id="msImport" class="secondary">${icon('files')}导入 CC Switch JSON</button>
     <p class="msNote">在弹出的 Windows 窗口中粘贴整段配置。也可在下方手填，保存时再输入密钥。</p>
     <label>接口协议<select id="msProtocol"><option value="anthropic">Anthropic Messages · Bearer</option><option value="anthropic-key">Anthropic Messages · x-api-key</option><option value="openai">OpenAI Chat Completions · Bearer</option></select></label>
     <label>API 地址（Base URL）<input id="msBase" type="url" autocomplete="off" placeholder="https://ai.api.tm" maxlength="230" spellcheck="false"></label>
     <label>模型 ID<input id="msModel" autocomplete="off" placeholder="deepseek-flash" maxlength="120" spellcheck="false"></label>
     <p id="msTarget"></p><p id="msKey"></p>
    </section>
    <section class="card"><h2>${icon('history')}分时计费</h2>
     <p>按供应商报价填写，每百万 tokens 的人民币价格。输入按缓存未命中价格估算。</p>
     <div class="msPrices"><span>时段</span><span>输入（元）</span><span>输出（元）</span>
     ${['off','peak'].map(k=>'<strong id="ms'+k+'">'+(k==='off'?'空闲':'高峰')+'</strong>'+['In','Out'].map(t=>'<input aria-label="'+(k==='off'?'空闲':'高峰')+(t==='In'?'输入':'输出')+'费率" id="ms'+k+t+'" inputmode="decimal" type="number" min="0.000001" step="any" placeholder="待填">').join('')).join('')}</div>
     <p>北京时间（UTC+8）周一至周五 09:00–12:00、14:00–18:00 为高峰，其余为空闲。按请求开始时间估费，发出前按较高费率预留。</p>
     <div class="msTools"><h3>联网搜索与抓取</h3>
     <label><input type="checkbox" id="msTools" ${data.official?'':'disabled'}>允许深研单独使用 DeepSeek 官方检索</label>
     <p>${official()} · 每次约 ¥0.005。搜索词和公开链接会发送给官方接口。现有四角色深研需要联网，未启用时会在预览阶段提示。</p></div>
    </section></div>
    <section class="card msActions"><div><strong id="msStatus" role="status">保存不会联网或启动研究。</strong><p>只在本机加密保存。更换地址或协议需重新输入密钥。请先核实平台可信度。</p></div>
     <div><button class="secondary" id="msReset">还原</button><button class="secondary" id="msReplace">更换密钥</button><button class="primary" id="msSave"></button></div></section>`;
   fill(c||{});
   for(const field of root.querySelectorAll('input,select'))field.addEventListener('input',refresh);
   node('Protocol').onchange=refresh;
   node('Test').onclick=()=>run('test');
   node('Import').onclick=()=>run('import');
   node('Reset').onclick=()=>{pending=null;form()};
   node('Replace').onclick=()=>run('replace');
   node('Save').onclick=()=>run(pending?'apply':reuse()?'save':'replace');
   if(node('Switch'))node('Switch').onclick=()=>run(active?'official':'custom');
   testResult();clock();
 }
 function testResult(){
   const r=data.connectionTest,n=node('TestResult');
   n.className='msTestResult '+(r?'msTest-'+r.state:'');
   if(!r){n.textContent='当前配置尚未测试。保存后点击「测试连接」验证。';return}
   const state={running:'测试中',success:'测试通过',warning:'需要检查',error:'测试失败'}[r.state]||'待验证';
   const tokens=r.inputTokens!=null?'输入 '+esc(r.inputTokens)+' / 输出 '+esc(r.outputTokens)+' tokens':'Token 用量未返回';
   n.innerHTML='<strong>'+state+'</strong><p>'+esc(r.message)+'</p>'+ (r.state==='running'?'':'<small>'+esc(r.testedAt.replace('T',' '))+' · '+esc(r.seconds)+' 秒 · '+(r.band==='peak'?'高峰':'空闲')+'时段<br>'+esc(r.model)+' · '+esc(r.route)+'<br>'+tokens+' · '+(r.cost!=null?'按填写费率估费 ¥'+esc(r.cost):'费用未知，以平台账单为准')+'</small>');
 }
 function fill(c){
   node('Base').value=c.base||'';node('Model').value=c.model||'';
   node('Protocol').value=c.protocol||'anthropic';
   for(const k of Object.keys(data.default))node(k).value=c.rates?.[k]||'';
   node('Tools').checked=!!(c.tools&&data.official);
   refresh();
 }
 function reuse(){return data.custom&&node('Base').value.trim()===data.custom.base&&node('Protocol').value===data.custom.protocol}
 function refresh(){
   const base=node('Base').value.trim().replace(/\/+$/,''),oa=node('Protocol').value==='openai';
   node('Target').textContent=base?'模型目标　'+(oa?base.replace(/\/chat\/completions$/,'')+'/chat/completions':base.replace(/\/v1(\/messages)?$/,'')+'/v1/messages'):'';
   node('Key').textContent=pending?'已读取加密密钥，10 分钟内填写费率并保存。':reuse()?'当前地址已有加密密钥，可直接保存费率。':'等待本机输入密钥';
   node('Base').readOnly=!!pending;node('Protocol').disabled=!!pending;
   node('Save').textContent=pending||reuse()?'保存并启用':'输入密钥并启用';
   node('Replace').hidden=!!pending||!reuse();
   const c=data.custom;
   const changed=!!pending||(c?node('Base').value.trim()!==c.base||node('Model').value.trim()!==c.model||node('Protocol').value!==c.protocol||node('Tools').checked!==!!c.tools||Object.keys(data.default).some(k=>node(k).value!==c.rates[k]):!!node('Base').value.trim()||!!node('Model').value.trim()||Object.keys(data.default).some(k=>!!node(k).value));
   node('Test').disabled=root.dataset.busy==='1'||changed||!(data.active==='custom'||data.official);
   node('Test').title=changed?'请先保存设置，再测试当前模型':'发送一次短请求，可能产生少量费用';
 }
 async function run(action){
   if(root.dataset.busy==='1')return;
   const custom={base:node('Base').value.trim(),protocol:node('Protocol').value,model:node('Model').value.trim(),tools:node('Tools').checked,
    rates:Object.fromEntries(Object.keys(data.default).map(k=>[k,node(k).value]))};
   const fields=[...root.querySelectorAll('button,input,select')].filter(f=>!f.disabled);
   const message=(s,error=false)=>{node('Status').textContent=s;node('Status').classList.toggle('msError',error)};
   root.dataset.busy='1';fields.forEach(f=>f.disabled=true);
   message(action==='test'?'正在测试已保存的模型，通常几秒，最多等待约 45 秒…':['import','replace'].includes(action)?'请在本机弹窗中操作，若未看到请查看 Windows 任务栏。':'正在核对本机配置…');
   if(action==='test'){
     node('Test').textContent='测试中…';
     node('TestResult').textContent='正在验证密钥、地址、模型和协议…';
   }
   try{
     const res=await call(action,{revision:data.revision,custom,ticket:pending});
     if(action==='test'){
       data.connectionTest=res.connectionTest;testResult();
       message(res.connectionTest.ok?'当前模型连接测试通过。':res.connectionTest.message,!res.connectionTest.ok);
     }else if(action==='import'){
       pending=res.ticket;
       const same=res.base===data.custom?.base&&res.model===data.custom?.model&&res.protocol===data.custom?.protocol;
       fill({...res,rates:same?data.custom.rates:null,tools:same&&data.custom.tools});
       message('已导入，核对地址、模型和费率后保存。');node('offIn').scrollIntoView({block:'nearest'});
     }else{
       data=res;pending=null;researchProfile=data.active==='custom'?'custom':data.official;
       form();message('已启用。请重新预览深研任务，尚未联网测试。');toast('配置已生效');
     }
   }catch(e){
     if(action==='test')node('TestResult').textContent='未收到完整测试结果。刷新页面可查看已记录的最近一次测试。'+e.message;
     message(e.message,true);toast(e.message)
   }
   finally{root.dataset.busy='0';fields.forEach(f=>f.disabled=false);node('Test').textContent='测试连接';refresh()}
 }
 form();
 clearInterval(settingsPage.timer);
 settingsPage.timer=setInterval(()=>{if(page==='settings')clock();else clearInterval(settingsPage.timer)},15000);
}
