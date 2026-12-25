'use strict';
const dataPage=(()=>{
 const host=$('#data'), stateNames={queued:'待开始',running:'下载中',paused:'已暂停',failed:'待处理',done:'已完成',cancelled:'已取消'};
 let timer,info,offset=0,version=0,instance='';
 const fmt=n=>Number(n).toLocaleString('zh-CN');
 const size=n=>n>2**30?(n/2**30).toFixed(1)+' GB':n>2**20?(n/2**20).toFixed(1)+' MB':Math.ceil(n/1024)+' KB';
 const stamp=s=>s?s.slice(0,19).replace('T',' '):'—';
 const act=(op,title,id='',primary=false,disabled=false)=>`<button type="button" class="${primary?'primary':'secondary'}" data-dc="${op}" data-job="${id}" ${disabled?'disabled':''}>${title}</button>`;
 const kinds=()=>({...info.kinds,...info.extras});
 const select=(id)=>`<select id="${id}">${Object.entries(id==='dcType'?kinds():{...info.kinds,...info.indexKinds}).map(([k,v])=>`<option value="${k}">${esc(v)}</option>`).join('')}</select>`;
 function render(){
  host.innerHTML=`<div class="dc-top"><div><h2>理杏仁 · 大陆股票与指数</h2><p>股票、指数分别存储，共用限速与断点。本地查询不调用模型。</p></div>
    <div class="dc-actions">${act('index-plan','指数全量下载','',true,!!info.indexPlanned||info.active!==null)}${act('help','配置说明')}${act('refresh','刷新')}</div></div>
   <div id="dcStats"></div><div class="dc-end" id="dcService"></div><div class="dc-end" id="dcSpeed"></div><div id="dcSummary" hidden></div><div id="dcAlert" role="status"></div>
   <div class="dc-tabs">${[['jobs','下载管理'],['local','本地查询'],['stock','数据清单'],['copy','移动盘备份']].map(([k,t])=>`<button type="button" data-view="${k}" class="${k==='jobs'?'selected':''}">${t}</button>`).join('')}</div>
   <section data-panel="jobs">
    <form id="dcPlan" class="dc-block"><div class="between"><h3>新建下载任务</h3><span id="dcToken"></span></div>
     <div class="dc-grid"><label>数据类型${select('dcKind')}</label>
       <label class="dc-other">股票范围<select id="dcScope"><option value="codes">指定股票</option><option value="all">全部在市 A 股</option></select></label>
       <label id="dcCodeBox">股票代码<input id="dcCodes" placeholder="601390, 601668" maxlength="3000"></label>
       <label class="dc-range">下载方式<select id="dcMode"><option value="range">按区间下载</option><option value="update">增量更新</option></select></label>
       <label class="dc-range">开始日期<input id="dcLo" type="date" value="${+info.today.slice(0,4)-5}-01-01" max="${info.today}"></label>
       <label class="dc-range">结束日期<input id="dcHi" type="date" value="${info.today}" max="${info.today}"></label>
     </div><div class="dc-end"><p id="dcHint"></p><button class="primary" type="submit">加入队列</button></div></form>
    <div class="dc-block"><div class="between"><h3>任务队列</h3><small>每批独立保存 · 已确认的队列自动续传</small></div><div id="dcList"></div></div>
   </section>
   <section data-panel="local" hidden><form id="dcSearch" class="dc-block">
    <h3>本地查询</h3><div class="dc-grid"><label>数据类型${select('dcType')}</label><label>证券代码<input id="dcCode" placeholder="基础信息可输入简称" maxlength="32"></label>
    <label>开始日期<input type="date" id="dcFrom"></label><label>结束日期<input type="date" id="dcTo"></label></div>
    <div class="dc-end"><p>日期筛选适用于基础信息以外的数据。展开每条记录查看原始字段。</p><button type="submit" class="primary">查询本地</button></div>
    <div id="dcRows"></div></form></section>
   <section class="dc-block" data-panel="stock" hidden><h3>数据清单</h3><p>显示请求覆盖的起止范围，中间可能有空档。空响应不会覆盖历史记录。</p><div id="dcStock"></div></section>
   <section class="dc-block" data-panel="copy" hidden><h3>移动盘备份</h3><div id="dcCopy"></div></section>`;
  $('#dcKind').onchange=hint;$('#dcMode').onchange=hint;$('#dcScope').onchange=hint;
  $('#dcPlan').onsubmit=async e=>{
   e.preventDefault();const b=e.submitter;b.disabled=true;
   try{
    const result=await api('data/action',{op:'plan',kind:$('#dcKind').value,codes:$('#dcCodes').value,all:$('#dcScope').value==='all',
       lo:$('#dcLo').value,hi:$('#dcHi').value,mode:$('#dcMode').value});
    toast('任务 #'+result.id+' 已加入队列，未联网');await refresh();
   }catch(err){toast(err.message)}finally{b.disabled=false}
  };
  $('#dcSearch').onsubmit=e=>{e.preventDefault();search(0)};
  hint();
 }
 function hint(){
  const k=$('#dcKind').value,index=k.startsWith('index-'),base=k==='company'||k==='index-list',snap=info.snapshots.includes(k)||['index-hot','index-tracking-fund'].includes(k);
  $('#dcScope').options[1].textContent=index?'全部已入库指数':'全部在市 A 股';
  $('#dcCodeBox').firstChild.nodeValue=index?'指数代码':'股票代码';
  $('#dcCodes').placeholder=index?'980022, 399006, 000300':'601390, 601668';
  $$('#data .dc-range').forEach(x=>x.hidden=base||snap);
  $('#dcCodeBox').hidden=base||$('#dcScope').value==='all';$('#data .dc-other').hidden=base;
  $('#dcHint').textContent=index?(base?'获取官方大陆指数完整名单。':k==='index-constituents'?'保存当前及历史月末样本，不代表已覆盖所有临时调样。':k==='index-weightings'?'按日期保存官方权重，月末全量与非月末前十大限制以原始来源为准。':snap?'保存实际取数日快照，不回填历史。':'按区间下载指数历史数据，支持增量更新。')+' 指数与股票同代码互不覆盖。':base?'自动分页核对大陆股票名单。批量下载仅选取有上市日期的 A 股，含风险警示股。加入队列不联网。':
    (snap?'保存当前快照，不回填历史。':$('#dcMode').value==='update'?'以本地最近请求日为准，日频回看 10 天，财报和事件回看 400 天，不早于开始日。':'每只股票按最多五年分批，同日记录以新批次为准。')+
    (info.metrics[k]?' 当前选取 '+info.metrics[k]+' 项指标，按基础名单排除已知金融股。':'')+
    (k==='announcement'?' 仅保存公告目录和原文链接。':'');
 }
 function draw(){
  const i=info;
  const backup=i.backupSync||{},backupProgress=backup.total?Math.floor((backup.completed||0)*100/backup.total):0;
  const s=i.service;
  const label=s?.pendingStop?'等待保存断点并'+(s.pendingStop==='restart'?'重启':'停止'):s?.supervised?'后台监护在线':s?.managed?'等待监护心跳':'普通启动';
  $('#dcService').innerHTML=s?'<small>'+esc(label)+' · 本次启动 '+esc(s.started)+'</small><small>'+(s.supervised?'服务异常退出后自动重启 · 手动暂停的任务保持暂停':'')+'</small>':'';
  $('#dcStats').innerHTML=[['D 盘 · 已使用',size(i.used),'主库 '+i.home],['可用空间',size(i.free),'低于 5 GB 时暂停下载'],
    ['有上市日期的 A 股',fmt(i.listedCount??i.companies)+' 家','已入库 '+fmt(i.inventory.reduce((n,x)=>n+x.n,0))+' 条明细'],
    ['F 盘 · 备份',backup.running?(backup.total?'同步中 '+backupProgress+'%':'建立备份点'):i.paired?(backup.phase==='error'||backup.phase==='interrupted'?'等待自动重试':'已连接'):'未连接',backup.running?fmt(backup.completed||0)+' / '+fmt(backup.total||0)+' 个文件':i.lastBackup?'完整备份 '+stamp(i.lastBackup.stamp):'暂无完整备份']].map(([t,n,f])=>`<div><small>${esc(t)}</small><b>${esc(n)}</b><small>${esc(f)}</small></div>`).join('');
  $('#dcToken').innerHTML=i.token?'<span class="dc-ok">Token 已配置 · 未验证权限</span>':'<button type="button" class="link" data-dc="help">Token 未配置 · 查看说明</button>';
  $('#dcAlert').textContent=i.active!==null||i.activity?i.activity:'';
  const linked=i.chain||[], pending=i.jobs.filter(x=>['queued','paused','failed'].includes(x.state)).sort((a,b)=>a.id-b.id);
  const p=i.pacing;
  const waiting=p?.cooldown>0;
  const retryTime=p?.retryAt?new Date(p.retryAt*1000).toLocaleTimeString('zh-CN',{hour12:false}):'';
  const reason=p?.detail||(p?.lastError==='429'?'接口限流':'网络异常');
  const waitText=waiting?reason+'，'+(retryTime?'预计 '+retryTime+' 自动重试，':'')+'还需约 '+fmt(p.cooldown)+' 秒。已保存进度，无需点击续传。':'';
  if(waiting&&i.active!==null)$('#dcAlert').textContent=waitText;
  const speed=p?'近 1 秒 '+fmt(p.perSecond)+' / '+p.limit+' 次 · 近 60 秒 '+fmt(i.perMinute)+' / '+p.minuteLimit+' 次 · 目标 '+p.rate+' 次/秒 · 在途 '+p.inFlight+' / '+p.workers+
    (p.cooldown?' · '+(p.lastError==='429'?'接口限流':'网络异常')+'，冷却剩余 '+fmt(p.cooldown)+' 秒':''):'近 60 秒已发出 '+fmt(i.perMinute||0)+' 次';
  $('#dcSpeed').innerHTML='<small>'+esc(speed)+'</small>'+(p?.officialSecondLimit?'<small>官方上限 '+p.officialSecondLimit+' 次/秒、'+p.officialMinuteLimit+' 次/分钟；本机预留余量，遇到限流自动降速。</small>':'')+
    (linked.length?'<small>顺序下载中，后续 '+linked.length+' 项 · 暂停当前任务可停止整个队列</small>':
    pending.length>1&&i.active===null?act('batch','顺序下载待处理任务（'+pending.length+'）','',false,!i.token):'');
  const summary=$('#dcSummary');
  const phase=i.expansion;
  const included=i.jobs.filter(j=>['paused','failed','queued','running'].includes(j.state));
  summary.hidden=!included.length&&!phase?.total;
  summary.innerHTML='';
  if(included.length){
    const left=included.reduce((n,j)=>n+j.total-j.completed,0),running=i.jobs.find(j=>j.state==='running');
    const remaining=!p?.cooldown&&i.perMinute>0&&running&&linked.length===included.length-1?Math.ceil(left/i.perMinute/60):0;
    summary.innerHTML='<b>剩余 '+fmt(left)+' 批</b>　'+included.length+' 项未完成'+
     (remaining&&i.perMinute>=90?'　·　按最近 60 秒的速度约需 '+fmt(remaining)+' 小时，实际耗时随数据量变化':'')+
     '<br><small>'+(i.auto?'自动续传已开启，服务重启后继续。异常批次将在本任务末尾补拉。':'仅已确认启动的队列会自动续传。')+' 手动暂停后不会自动启动。</small>';
  }
  if(phase?.total){
    const queued=i.jobs.filter(j=>j.mode==='expansion'),first=included.filter(j=>j.mode!=='expansion');
    const count=arr=>arr.reduce((n,j)=>n+j.total-j.completed,0);
    const scheduled=queued.some(j=>linked.includes(j.id)||j.state==='running');
    const status=phase.done===phase.total?'已完成':phase.blocked?
     (scheduled?'已预约，第一轮无缺口后自动开始':'等待第一轮完成，未在运行队列'):
     (scheduled?'正在执行':phase.failed?'有任务待处理':'未在运行队列');
    summary.innerHTML+='<p><b>第二轮扩充 · '+status+'</b>　完成 '+phase.done+' / '+phase.total+' 项'+
      (phase.failed?'　待处理 '+phase.failed+' 项':'')+'<br>第一轮剩余 '+fmt(count(first))+' 批　第二轮剩余 '+fmt(count(queued))+' 批（按退市名单补充批次）</p>';
  }
  const rank=j=>j.state==='running'?-2:linked.includes(j.id)?linked.indexOf(j.id):j.state==='failed'||j.state==='paused'?-1:1000;
  $('#dcList').innerHTML=i.jobs.slice().sort((a,b)=>rank(a)-rank(b)).map(j=>{
    const gated=j.mode==='expansion'&&i.expansion?.blocked;
    const active=j.state==='running',ended=linked.includes(j.id)||['done','cancelled'].includes(j.state);
    const phase=gated&&j.state==='queued'?'等待第一轮':active&&waiting?'等待自动重试':active&&p?.probing?'正在测试连接':linked.includes(j.id)?'等待自动补拉':j.state==='done'&&(j.closedGaps||j.missingFields)?'已完成（含缺口记录）':stateNames[j.state];
    return `<article><div class="between"><strong>#${j.id} · ${j.mode==='expansion'?'第二轮 · ':''}${esc(kinds()[j.kind])}</strong><span class="dc-status ${active&&waiting?'failed':j.state}">${phase}</span></div>
     <p>${esc(j.scope)}　·　${j.lo} 至 ${j.hi}　·　${j.kind==='company'&&!j.completed?'待分页':fmt(j.completed)+' / '+fmt(j.total)+' 批'}　·　${fmt(j.n)} 条返回${j.empty?'　·　'+j.empty+' 批为空':''}${j.duplicates?'　·　已核实重复 '+fmt(j.duplicates)+' 条':''}${j.gaps?'　·　待补 '+fmt(j.gaps)+' 批':''}${j.skipped?'　·　跳过 '+j.skipped+(j.kind==='company'?' 只 B 股':j.kind==='retired-list'?' 条资料不全或重复记录':' 只金融股或未分类股票'):''}</p>
     ${j.closedGaps?'<p class="dc-msg">已记录未获取 '+fmt(j.closedGaps)+' 批，已下载数量按实际保留。</p>':''}
     ${j.missingFields?'<p class="dc-msg">有 '+fmt(j.missingFields)+' 项指标不受接口支持，详见处理记录。</p>':''}
     <progress max="${j.total}" value="${j.completed+(j.closedGaps||0)}"></progress>
     ${active&&waiting?'<p class="dc-msg">'+esc(waitText)+'</p>':''}
     ${j.msg?'<p class="dc-msg">'+(linked.includes(j.id)?'此前异常，已安排自动补拉。':'')+esc(j.msg)+'</p>':''}
     <div class="dc-end"><small>创建于 ${stamp(j.created)}</small><div class="dc-actions">${j.notes||j.closedGaps?act('records','查看处理记录',j.id):''}${ended?'':active?act('pause','暂停',j.id):act('cancel','取消任务',j.id)+act('start',j.state==='queued'?'开始下载':'从断点继续',j.id,true,gated||!i.token||i.active!==null)}</div></div></article>`;
  }).join('')||'<div class="dc-empty">暂无下载任务。加入队列后可查看进度，未配置 Token 也能保存计划。</div>';
  $('#dcStock').innerHTML=`<div class="dc-scroll"><table><thead><tr><th>数据类型</th><th>股票数</th><th>记录数</th><th>请求区间</th><th>上次同步</th></tr></thead><tbody><tr><td>基础信息</td><td>${fmt(i.companies)}</td><td>${fmt(i.companies)}</td><td>当前名单</td><td>${stamp(i.directoryStamp)}</td></tr>
   ${i.inventory.map(x=>`<tr><td>${esc(kinds()[x.kind])}</td><td>${fmt(x.stocks)}</td><td>${fmt(x.n)}</td><td>${x.lo} 至 ${x.hi}</td><td>${stamp(x.stamp)}</td></tr>`).join('')}</tbody></table></div>`;
  $('#dcCopy').innerHTML=backup.engine==='restic'?`<p>主库　${esc(i.home)}\\Lixinger</p><p>备份仓库　${esc(backup.folder)} · ${i.paired?'已连接':'等待F盘'}</p>
   <p>Restic 增量仓库已启用，每6小时检查一次。相同内容合并保存，历史快照完整保留。备份包含理杏仁索引、下载进度、Parquet与公告PDF。</p>
   <p>${esc(backup.message||'等待定时检查')}</p>
   ${backup.running?'<progress max="'+Math.max(1,backup.total||0)+'" value="'+(backup.completed||0)+'"></progress>':''}
   <p>本轮已处理 ${fmt(backup.completed||0)} / ${fmt(backup.total||0)} 个文件 · 逻辑数据 ${size(backup.bytes||0)}</p>
   <p>${backup.running && backup.phase==="copying" ? "正在计算本轮增量，文件与新增存储统计将在写入结束后显示。" : "新增或变化 "+fmt(backup.copied||0)+" 个 · 未变化 "+fmt(backup.reused||0)+" 个 · 本轮新增存储 "+size(backup.storedBytes||0)}</p>
   <p class="dc-msg">每轮进度重新计数，已写入的内容块会复用。仓库可在其他电脑用官方 Restic 与恢复密钥还原。旧文件快照保留。首次及每30天通读校验，其他轮次检查仓库结构。断盘后自动重试。为保证索引和文件一致，备份期间新的数据写入会等待。</p>
   <p>最近完整快照　${esc(backup.last_snapshot?backup.last_snapshot.slice(0,12):'等待首次完成')}　·　最近校验 ${esc(backup.checked||'等待')}　·　最近通读校验 ${esc(backup.verified||'等待')}</p>
   <div class="dc-end"><small>自动解密凭据保存在当前 Windows 用户下。恢复密钥另存于本机文档目录 InvestmentBackupRecovery。</small>${act('backup','立即增量备份','',true,!i.paired||backup.running)}</div>`:`<p>主库　${esc(i.home)}\\Lixinger</p><p>备份位置　${esc(i.backup)} · ${i.paired?'已绑定':'请接入已绑定的梵想移动硬盘'}</p>
   <p>自动增量备份已开启：连接已绑定F盘时每6小时检查，下载队列结束且有新增数据时补一次（间隔至少15分钟）。可与下载并行，保留以往快照。备份含理杏仁索引、下载进度、Parquet和公告PDF，不含Token、持仓和研报。</p>
   <p>${esc(backup.message||'等待自动备份检查。')}</p>
   ${backup.running?'<progress max="'+Math.max(1,backup.total||0)+'" value="'+(backup.completed||0)+'"></progress><p>已处理 '+fmt(backup.completed||0)+' / '+fmt(backup.total||0)+' 个文件 · 已复制 '+fmt(backup.copied||0)+' · 复用 '+fmt(backup.reused||0)+' · 数据量 '+size(backup.bytes||0)+'</p>':''}
   <p class="dc-msg">新增或变化文件复制后校验SHA256，未变文件复用已校验快照。以完整快照和latest.json为准；.partial目录表示尚未完成。意外断盘后保留已校验文件，重新接入会自动重建备份点。备份期间请保持连接。</p>
   <div class="dc-end"><small>${i.lastBackup?'最近完整备份　'+esc(i.lastBackup.folder)+' · '+size(i.lastBackup.bytes):'暂无完整备份'}</small>${act('backup','立即增量备份','',true,!i.paired||backup.running)}</div>`;
 }
 async function refresh(){
  clearTimeout(timer);const v=++version;
  try{
   const data=await api('data/status');if(v!==version)return;
   if(data.service?.instance&&instance!==data.service.instance){
    const init=await api('init');if(v!==version)return;
    if(init.instance!==data.service.instance)throw Error('服务正在切换');
    instance=init.instance;key=init.key;
   }
   $('#health').textContent='本地服务在线';$('#health').classList.add('ok');
   info=data;if(!$('#dcPlan')||data.extras&&!$('#dcType option[value=fs-core]'))render();draw();
   if(page==='data')timer=setTimeout(refresh,info.active===null?30000:document.hidden?15000:3500);
  }catch(e){
   if(v!==version)return;
   $('#health').textContent='正在重连';$('#health').classList.remove('ok');
   if($('#dcService'))$('#dcService').textContent='等待数据中心响应…';
   const message='暂时无法更新下载进度，5 秒后重连本机服务。';
   if($('#dcAlert'))$('#dcAlert').textContent=message;else host.textContent=message;
   if(page==='data'&&v===version)timer=setTimeout(refresh,5000)
  }
 }
 function help(){
  modal('理杏仁 · 本机设置',`<h3>1. 配置开放平台 Token</h3><p>双击 AI-Berkshire.cmd 同目录中的 Lixinger-Setup.cmd。在本机窗口粘贴 Token，输入不会回显。配置由 Windows 当前用户加密保存，不需要发给聊天助手。</p>
    <h3>2. 下载前确认授权</h3><p>请确认个人套餐允许本地存储与使用。先下载基础信息，再选一只股票和短区间核对权限。加入队列只保存计划，点击开始并确认后才会向理杏仁提交证券代码、日期和所选指标。</p>
    <h3>3. 请求频率与暂停</h3><p>全队列共用限速，初始目标每秒 10 次，最多 4 个请求在途。任意 1 秒最多 12 次，任意 60 秒最多 720 次。遇到 429 全队列至少等待 60 秒，从每秒 3 次逐步恢复。连续网络异常会延长等待并自动恢复。单批校验失败会在任务末尾补拉，仍失败则保留缺口并继续下一项。权限异常或磁盘不足时停止。</p>
    <h3>4. 更新与备份</h3><p>按区间回填历史，增量更新会回看近期数据。已确认的下载队列在服务重启后自动恢复，手动暂停可关闭本次自动续传。仅在备份时需要 F 盘。</p>`);
 }
 async function search(n){
  offset=n;const q=new URLSearchParams({code:$('#dcCode').value.trim(),kind:$('#dcType').value,lo:$('#dcFrom').value,hi:$('#dcTo').value,offset:n});
  const target=$('#dcRows');
  try{
   const r=await api('data/query?'+q);
   target.innerHTML=(r.stamp?'<p>上次同步 '+esc(stamp(r.stamp))+'</p>':'')+(r.rows.map(x=>`<details><summary>${esc(x.code)}　${esc(x.day)}　${esc(String(x.data.name||x.data.companyName||x.data.linkText||x.data.reportType||'查看记录').slice(0,85))}</summary><pre>${esc(JSON.stringify(x.data,null,2))}</pre></details>`).join('')||'<p class="dc-empty">本地暂无匹配数据，未发起联网查询。</p>')+
   '<div class="dc-actions">'+(offset?act('prev','上一页'):'')+(r.more?act('next','下一页'):'')+'</div>';
  }catch(e){target.textContent=e.message}
 }
 async function send(op,id,chain=[]){try{await api('data/action',{op,id,chain,auto:op==='start',confirm:op==='start'});await refresh()}catch(e){toast(e.message)}}
 host.addEventListener('click',async e=>{
  const b=e.target.closest('button');if(!b||b.disabled)return;
  const {view,dc,job}=b.dataset;
  if(view){$$('#data [data-panel]').forEach(x=>x.hidden=x.dataset.panel!==view);$$('#data [data-view]').forEach(x=>x.classList.toggle('selected',x===b));return}
  if(!dc)return;
  if(dc==='refresh')return refresh();
  if(dc==='help')return help();
  if(dc==='prev'||dc==='next')return search(offset+(dc==='prev'?-30:30));
  const id=Number(job);
  if(dc==='index-plan'){
   modal('指数全量下载','<p>复用本机密钥，在 D 盘保存官方全部大陆指数的行情、财报、估值、样本、权重和资金数据。历史从 1990 年起请求至昨天，返回范围以接口实际可用数据为准。样本名单保存月末快照，跟踪基金及收益率保存当前快照。全部任务共用现有限速与断点续传，不调用 AI 模型。</p>',
    '<button class="secondary" data-action="close">返回</button><button class="primary" id="dcIndexSure">确认下载</button>');
   $('#dcIndexSure').onclick=async()=>{
    $('#dcIndexSure').disabled=true;
    try{
     const r=await api('data/action',{op:'index-plan'});
     await api('data/action',{op:'start',id:r.id,chain:r.chain,auto:true,confirm:true});
     dialog.close();await refresh();
    }catch(e){toast(e.message);$('#dcIndexSure').disabled=false}
   };return
  }
  if(dc==='records')return records(id,0);
  if(dc==='batch'){
   const jobs=info.jobs.filter(x=>['queued','paused','failed'].includes(x.state)).sort((a,b)=>a.id-b.id);
   if(!jobs.length)return;
   modal('顺序下载待处理任务','<p>按编号依次访问理杏仁开放平台，网络中断或服务重启后自动续传。单批异常会补拉，仍有缺口时继续下一项。手动暂停可停止整组。请确认有权下载及保存下列数据。</p>'+
    jobs.map(j=>'<p>#'+j.id+' '+esc(kinds()[j.kind])+' · '+esc(j.scope)+' · '+j.lo+' 至 '+j.hi+' · 剩余 '+fmt(j.total-j.completed)+' 批</p>').join(''),
    '<button data-action="close" class="secondary">返回</button><button class="primary" id="dcBatchSure">确认顺序下载</button>');
   $('#dcBatchSure').onclick=()=>{dialog.close();send('start',jobs[0].id,jobs.slice(1).map(j=>j.id))};return
  }
  if(['start','cancel','backup'].includes(dc)){
   const j=info.jobs.find(j=>j.id===id),start=dc==='start',copy=dc==='backup';
   const title=start?'确认访问理杏仁':copy?'创建备份':'取消任务';
   const msg=copy?'将当前索引和下载数据增量备份到 '+info.backup+'。可与下载并行，不会覆盖以往快照。':start?
    '#'+id+' · '+kinds()[j.kind]+'　'+j.scope+'　'+(j.kind==='company'?'自动分页获取在市 A 股名单':j.lo+' 至 '+j.hi+'，剩余 '+(j.total-j.completed)+' 批')+'。中断或重启后自动续传，手动暂停后停止。仅访问理杏仁开放平台，请确认有权下载和本地保存。不会调用 AI 模型。':'取消任务 #'+id+' 后无法续传，已经入库的数据将保留。';
   modal(title,'<p>'+esc(msg)+'</p>','<button data-action="close" class="secondary">返回</button><button class="primary" id="dcSure">'+(start?'确认下载':copy?'确认备份':'确认取消')+'</button>');
   $('#dcSure').onclick=()=>{dialog.close();send(dc,id)};return
  }
  await send(dc,id)
 });
 async function records(id,n){
  try{
   const r=await api('data/recovery?id='+id+'&offset='+n);
   modal('任务 #'+id+' · 处理记录',
    r.notes.map(x=>'<details><summary>'+esc(x.note)+' · '+esc(stamp(x.stamp))+'</summary><pre>'+esc(JSON.stringify(JSON.parse(x.details),null,2))+'</pre></details>').join('')+
    r.rows.map(x=>'<p><b>批次 '+(x.seq+1)+' · '+esc(x.code)+'</b>　'+esc(x.lo)+' 至 '+esc(x.hi)+
      (x.title?'<br>'+esc(x.title):'')+'<br>'+esc(x.reason)+'</p>').join(''),
    '<button data-action="close" class="secondary">关闭</button>'+
    (n?'<button class="secondary" id="dcRecPrev">上一页</button>':'')+
    (r.more?'<button class="primary" id="dcRecNext">下一页</button>':''));
   if(n)$('#dcRecPrev').onclick=()=>records(id,n-30);
   if(r.more)$('#dcRecNext').onclick=()=>records(id,n+30);
  }catch(e){toast(e.message)}
 }
 return refresh;
})();
