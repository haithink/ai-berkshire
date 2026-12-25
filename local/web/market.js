'use strict';
const marketUI=(()=>{
 const root=$('#market'),q=s=>root.querySelector(s),fmt=(v,d=1)=>v==null?'—':Number(v).toLocaleString('zh-CN',{maximumFractionDigits:d,minimumFractionDigits:d}),
 pct=v=>v==null?'—':fmt(v)+'%',cash=v=>'¥'+fmt(v/1e6,4),number=v=>fmt(v,0),
 heads=['商业模式与护城河','财务与估值','行业与竞争','风险与管理层'],
 phases={queued:'待研究',running:'研究中',gap:'保留断点',done:'已汇总'},
 tone=x=>x==null?'':x>=20?'msGood':x<0?'msPoor':'',
 chip=(v,cl='')=>`<span class="mkChip ${cl}">${esc(v)}</span>`;
 let rows=[],filtered=[],st=null,timer=0,when=0,sort='score',dir=-1,pg=0,mode='all',locked=false,epoch=0;
 const filters=[['all','全部'],['pilot','试点'],['done','已汇总'],['good','评分 ≥ 85'],['margin','安全边际 ≥ 30%'],['low','分位 ≤ 20%'],['track','长期跟踪'],['full','重点深研'],['gaps','待核与断点']];
 const valid=(r,k)=>k==='all'||({pilot:r.phase==='pilot',done:r.state==='done',good:r.score>=85,margin:r.margin>=30,low:r.rank!=null&&r.rank<=20,track:r.track&&r.track<=25,full:!!r.track,gaps:r.gaps>0||r.state==='gap'||r.deep==='gap'||r.missing>0})[k];
 const action=(id,t,cl='secondary')=>`<button class="${cl}" data-mka="${id}">${t}</button>`;
 function layout(){
 root.innerHTML=`<div class="card mkTop"><div id="mkOverview">正在读取研究队列…</div></div>
 <section class="card mkStock"><div class="between"><h2>${icon('files')}研究清单 <small id="mkCount"></small></h2><div class="mkFlex">${action('method','方法与口径','link')}${action('export','导出 CSV')}</div></div>
 <div class="mkFlex mkFilters"><input id="mkText" type="search" placeholder="代码、名称或行业" aria-label="搜索股票"><select aria-label="行业" id="mkSector"><option value="">全部行业</option></select>
 <select aria-label="市场" id="mkExchange"><option value="">沪深北</option><option value="sh">沪市</option><option value="sz">深市</option><option value="bj">北交所</option></select>
 <select aria-label="质量筛选" id="mkMore"><option value="">更多条件</option><option value="earn">连续十年盈利</option><option value="div">连续五年分红</option><option value="moat">护城河 ≥ 80</option><option value="safe">低估且置信度较高</option><option value="fall">价格回落，资料未变</option><option value="watch">新进入观察区</option><option value="new">未持有</option></select>
 ${action('clear','清空筛选','link')}</div>
 <div class="mkFlex" id="mkTabs"></div><div class="mkScroll" id="mkTable"></div><div class="mkPages" id="mkPages"></div></section>
 <p class="mkNote">点击股票查看四份底稿、证据、估值公式与历次快照。风险抵御评分越高表示越稳健。行情与模型观点分别标注日期。</p>`;
 for(const id of ['#mkText','#mkSector','#mkMore','#mkExchange'])q(id).oninput=()=>{pg=0;render()};
 }
 function overview(){
   const t=st,m=t.money,c=t.counts,g=t.deep,done=c.done||0,n=t.total,progress=n?100*done/n:0,review=t.quality;
   const badge=t.finished?'本轮结束':!t.enabled?'已暂停':!t.off?'高峰等待':t.retryIn?'等待重试':t.probing?'验证连接':t.ranked?'重点跟踪':t.passed?'全量研究':'分层试点';
   const info=t.feed||{},d=info.quoteDay||'更新中';
   const spend=m.spent-m.held;
   const estimate=done&& !t.ranked?cash(spend*(n-done)/done):'—';
   q('#mkOverview').innerHTML=`<div class="between mkHead"><div><div class="mkLabel">沪深北 A 股 · 剔除 ST、*ST 和存托凭证</div><h2>四角色联合研究 ${chip(badge,t.finished||t.enabled&&t.off&&!t.retryIn?'msGood':'msPoor')}</h2></div><div class="mkFlex">${action('refresh','同步数据')}${action(t.enabled?'pause':'resume',t.enabled?'暂停研究':t.finished?'启动增量研究':t.profile?'继续研究':'启动研究','primary')}</div></div>
    <div class="mkMetrics">${[['覆盖公司',number(n)],['已汇总',number(done)],['研究中',number(c.running||0)],['保留断点',number((c.gap||0)+(g.gap||0))],['重点深研',(g.done||0)+' / '+(t.ranked?Object.values(g).reduce((a,b)=>a+b,0):100)],['模型用量（tokens）',number(m.input+m.output)]].map(([k,v])=>`<div><small>${k}</small><b>${v}</b></div>`).join('')}</div>
    <div class="mkProgress"><div><div class="between"><strong>全量进度</strong><span>${fmt(progress,2)}%</span></div><progress value="${done}" max="${n||1}"></progress>
    <p>${esc(t.refreshError?'数据更新暂缓 · '+t.refreshError:t.blocked||t.note)}</p></div>
    <div><div class="between"><strong>预算占用</strong><span>${cash(m.spent)} / ¥500</span></div><progress value="${m.spent}" max="${t.cap}"></progress>
    <p>已结算估费 ${cash(spend)} · 在途及未知 ${cash(m.held)} · 剩余 ${cash(t.cap-m.spent)}</p></div></div>
    <div class="mkCaption">${esc(t.profile?.model||'等待配置')}　·　仅空闲时段付费　·　行情 ${esc(d)}　·　名录 ${esc(info.day||'同步中')}　·　周一至周五 17:00 后更新数据</div>
    <details id="mkAudit" ${q('#mkAudit')?.open?'open':''}><summary>费用、数据覆盖和试点验收</summary>
    <p>输入 ${number(m.input)}，输出 ${number(m.output)} tokens，调用记录 ${m.calls} 笔，费用未知 ${m.unknown} 笔，在途 ${m.sending} 笔。未知请求按预留上限占用预算。${estimate==='—'?'':'按当前均费估计剩余简报约 '+estimate+'，不含后续重点深研。'}以实际用量和平台账单为准。</p>
    <p>北京时间周一至周五 09:00–12:00、14:00–18:00 暂停发单，提前一分钟停止派发。周末全天运行。全市场累计额度不随日期或重启重置。${t.rateLimitSeconds?'网络异常或 HTTP 429 时，等待 '+t.rateLimitSeconds+' 秒后先用一个待续研请求验证连接，成功后恢复并行。同批报错不延长倒计时，未知费用继续预留。':''}</p>
    <p>试点已占 ${cash(m.trial)} / ¥5。${review?`${review.pass?'已通过':'未通过'}，验收时汇总 ${review.done} 家，有搜索证据 ${review.web} 家，通过基础引文和数值检查 ${review.clean} 家。`:'门槛为 30 家至少汇总 27 家，其中至少 21 家匹配外部检索，至少 21 家通过引文及文本数值初检。'}</p>
    <p>剔除风险警示等标的 ${info.st??'—'} 家，行情复核另剔除 ${info.quoteExcluded??'—'} 家，取得报价 ${info.quotes??'—'} 家，增量财报 ${info.freshFS??'—'} 家，本地档案异常 ${info.bad?.length||0} 家。${esc((info.issues||[]).join(' · '))}</p>${(c.gap||g.gap)?action('retry','复核断点'):''}</details>`;
 }
 function render(){
   const term=q('#mkText').value.trim().toUpperCase(),sector=q('#mkSector').value,ex=q('#mkExchange').value,more=q('#mkMore').value;
   const all=rows.filter(r=>(!term||(r.name+r.code+r.sector+r.sub).toUpperCase().includes(term))&&(!sector||r.sector===sector)&&(!ex||r.exchange===ex)&&
    (!more||({earn:r.profitYears>=10,div:r.divYears>=5,moat:r.scores[0]>=80,safe:r.margin>=20&&r.grade==='中等'&&r.confidence==='中等',fall:r.signal==='价格回落，资料未变',watch:r.signal==='进入30%观察区',new:r.held===false})[more]));
   q('#mkTabs').innerHTML=filters.map(([k,v])=>`<button class="${mode===k?'active':''}" data-mkf="${k}">${v} <span>${number(all.filter(r=>valid(r,k)).length)}</span></button>`).join('');
   const comparable=r=>sort.startsWith('s:')?r.scores[+sort[2]]:r[sort];
   filtered=all.filter(r=>valid(r,mode)).sort((a,b)=>{
    const x=comparable(a),y=comparable(b);
    return x==null||y==null?(x==null)-(y==null):dir*(typeof x==='number'?x-y:String(x).localeCompare(String(y),'zh-CN'))
   });
   q('#mkCount').textContent=number(filtered.length)+' 家';
   const max=Math.max(1,Math.ceil(filtered.length/30));pg=Math.min(max-1,Math.max(0,pg));
   const cols=[['code','公司 / 行业'],['score','综合'],['s:0','护城河'],['s:1','财务'],['s:2','行业'],['s:3','风控'],['price','现价'],['margin','安全边际'],['negative','悲观边际'],['rank','历史分位'],['grade','置信度'],['roe5','5年ROE'],['divYield','股息率'],['profitCagr','利润增速']];
   q('#mkTable').innerHTML=`<table><thead><tr>${cols.map(([k,l])=>`<th><button data-mks="${k}">${l}${sort===k?(dir===1?' ↑':' ↓'):''}</button></th>`).join('')}</tr></thead><tbody>${filtered.slice(pg*30,pg*30+30).map(r=>`<tr data-mkcode="${r.code}"><td><button class="link" data-mkcode="${r.code}">${esc(r.name)} ${r.code}</button><small>${esc(r.sub)}${r.held?' · 已持有':''}${r.track?' · 重点 '+r.track:''}</small>${r.signal?chip(r.signal):''}</td>
    <td>${r.score==null?chip(phases[r.state]||'待研究',r.state==='gap'?'msPoor':''):`<b>${fmt(r.score)}</b>${r.gaps?'<small>待核 '+r.gaps+'</small>':''}`}</td>
    ${heads.map((_,i)=>`<td>${r.scores[i]??'—'}</td>`).join('')}<td>${fmt(r.price,2)}</td>
    <td class="${tone(r.margin)}">${pct(r.margin)}<small>${esc(r.zone)}</small></td><td class="${tone(r.negative)}">${pct(r.negative)}</td>
    <td>${pct(r.rank)}<small>${r.basis}</small></td><td>${esc(r.grade||r.confidence)}<small>${r.grade?'研究':'估值'}</small></td><td>${pct(r.roe5)}</td><td>${pct(r.divYield)}</td><td>${pct(r.profitCagr)}</td></tr>`).join('')}</tbody></table>${filtered.length?'':'<p class="mkEmpty">'+(rows.length?'没有符合条件的公司。':'正在准备全市场数据，页面会自动刷新。')+'</p>'}`;
   q('#mkPages').innerHTML=`<button data-mkp="0">首页</button><button data-mkp="${pg-1}">上一页</button> ${pg+1} / ${max} <button data-mkp="${pg+1}">下一页</button><button data-mkp="${max-1}">末页</button>`;
 }

 function textBlock(s){return `<div class="mkText">${esc(s)}</div>`}
 function detailView(o){
    const d=o.doc,r=o.report,old=o.version!==o.current,peer=d.peer||{};
    const section=(title,inside,open=false)=>`<details ${open?'open':''}><summary>${esc(title)}</summary>${inside}</details>`;
    const link=n=>/^https?:\/\/[a-z0-9.-]+\//i.test(n.url)?`<a href="${esc(n.url)}" target="_blank" rel="noopener noreferrer">${esc(n.date+' '+n.title)}</a>`:esc(n.title);
    const pairs=(a)=>`<div class="mkPairs">${a.map(([l,v])=>`<div><small>${esc(l)}</small><b>${esc(v??'—')}</b></div>`).join('')}</div>`;
    const latest=d.latest;
    const table=(cols,lines)=>`<div class="mkScroll"><table><thead><tr>${cols.map(col=>'<th>'+esc(col)+'</th>').join('')}</tr></thead><tbody>${lines.map(line=>'<tr>'+line.map(x=>'<td>'+esc(x??'—')+'</td>').join('')+'</tr>').join('')}</tbody></table></div>`;
    const summary=`<article class="mkDetails">
     <p>${esc(d.sector)} / ${esc(d.sub)}　·　${esc(d.exchange.toUpperCase())}　·　${esc(d.source)} ${esc(d.day)}</p>
     ${pairs([['最新价格',fmt(d.price,2)],['中性安全边际',pct(d.margin)],['估值置信度',d.confidence],['综合评分',r?fmt(r.score):phases[o.state]],['判断置信度',r?.confidence],['四角色研究日',r?.date?.slice(0,10)]])}
     ${r?`<h3>联合判断 ${old?'· 历史版本':''}</h3><p>底稿行情 ${esc(r.day)} ¥${fmt(r.price,2)}，当时中性边际 ${pct(r.margin)}。下方估值随行情更新。</p>${textBlock(r.final)}${r.gaps.length?textBlock('待核 · '+r.gaps.join('，')):''}
     ${r.roles.map((x,i)=>section(heads[i]+' · '+x.score+' 分',textBlock(x.text))).join('')}`:textBlock(o.error||'正在等待研究结果。可先查看下方本地数据。')}
     ${section('三种估值情景和风险',`<p>${esc(d.focus)}</p>${d.values.length?table(['情景','每股估值（元）','安全边际'],['悲观','中性','乐观'].map((x,i)=>[x,fmt(d.values[i],2),pct(d.margins[i])])):''}
       ${textBlock([d.calc,...d.inputs,...d.risk,...d.missing].join('\n'))}
       <p>股本 ${number(d.shares)} 股 · ${esc(d.shareDay)}　历史估值截至 ${esc(d.history)}</p>
       ${pairs([['PE / 五年分位',fmt(d.pe,2)+' / '+pct(d.peRank)],['PB / 五年分位',fmt(d.pb,2)+' / '+pct(d.pbRank)],['股息率 / 分位',pct(d.divYield)+' / '+pct(d.yieldRank)],['每股滚动归母',fmt(d.epsTTM,3)],['每股归母净资产',fmt(d.bps,3)],['最大回撤 / 年化波动',pct(d.drawdown)+' / '+pct(d.volatility)]])}`,true)}
     ${section('财务与同业比较',`<p>报表期 ${esc(latest.end)} · 披露 ${esc(latest.filed)} · 金额为亿元，分红为元/股</p>
     ${pairs([['营收 / 同比',fmt(latest.revenue)+' / '+pct(d.revChange)],['归母 / 同比',fmt(latest.profit)+' / '+pct(d.earnChange)],['资产负债率',pct(latest.debt)],['商誉 / 权益',pct(latest.goodwill)],['毛利率 / 净利率',pct(latest.gross)+' / '+pct(latest.net)],['应收 / 存货',fmt(latest.ar)+' / '+fmt(latest.inventory)],['经营现金流 / 净利润',fmt(latest.cash,2)],['研发费用率',pct(latest.rd)],['最近质押披露 '+d.pledgeDay,pct(d.pledge)],['连续盈利 / 分红',d.profitYears+' 年 / '+d.divYears+' 年'],['营收复增 '+d.growthYears+'年',pct(d.revCagr)],['利润复增 '+d.growthYears+'年',pct(d.profitCagr)],...Object.entries(latest.risk||{})])}
     ${table(['年报','收入','归母','ROE','ROIC','毛利率','净利率','经营现金','资本开支','FCF','分红'],d.annual.map(v=>[v.end.slice(0,4),v.revenue,v.profit,pct(v.roe),pct(v.roic),pct(v.gross),pct(v.net),v.ocf,v.capex,v.fcf,v.dps]))}
     <p>同业从高到低排名，按申万一级行业</p>
     ${table(['指标','名次','样本数','中位数'],Object.entries(peer).map(([k,a])=>[({roe5:'5年ROE',profitCagr:'利润复增',pe:'PE',pb:'PB'})[k],...a]))}`)}
     ${section('证据与原始披露',textBlock(d.business+' \n'+d.products.join('、')+'\n'+d.regulatory.join('\n'))+d.notices.map(n=>'<p>'+link(n)+'</p>').join('')+
      (r?Object.entries(r.evidence).map(([k,v])=>textBlock('['+k+'] '+v)).join('')+r.web.map(n=>'<p>'+link(n)+'</p>').join(''):''))}
     ${o.full?section('重点深研 · 第 '+o.full.rank+' 名',o.full.report?o.full.report.parts.map(([title,body])=>section(title,textBlock(body))).join(''):textBlock(o.full.error||phases[o.full.state]),true):''}
     ${section('研究版本与每日快照',o.history.map(h=>`<button class="link" data-version="${esc(h.version)}">${esc(h.updated.slice(0,16))} · ${phases[h.state]}</button>`).join('　')+table(['快照行情日','价格','PE','PB','边际'],o.snapshots.map(v=>[v.day,v.price,v.pe,v.pb,pct(v.margin)])))}
     ${section('近 60 笔费用',table(['时间','步骤','状态','输入','输出','估费或预留'],o.ledger.map(v=>[v.at.slice(5,19),v.stage,({ok:'已结算',sending:'在途',invalid:'未采纳',unknown:'未知',unsent:'未发出'})[v.status],v.input,v.output,'¥'+(v.cost/1e6).toFixed(6)]))+textBlock([...new Set(o.ledger.map(v=>v.detail).filter(Boolean))].join('\n')))}
    </article>`;
    modal(d.name+' · '+d.code,summary,`<button class="secondary" data-action="close">关闭</button><button id="mkDrill" class="primary">打开完整研究预览</button>`);
    $('#mkDrill').onclick=async()=>{try{await ensureSkillCatalog();dialog.close();gotoSkill('investment-team',{subject:d.name+' '+d.code},true);switchEngine('deep')}catch(e){toast(e.message)}};
    $$('#modalBody [data-version]').forEach(el=>el.onclick=()=>show(d.code,el.dataset.version));
 }
 async function show(code,v=''){try{detailView(await api('market/detail?code='+encodeURIComponent(code)+'&version='+encodeURIComponent(v)))}catch(e){toast(e.message)}}
 function download(){
  const csv=[['代码','公司','行业','行情日','价格','综合','护城河','财务','行业竞争','风控','中性边际%','悲观边际%','置信度','研究状态','最近研究时间'],...filtered.map(x=>[x.code,x.name,x.sector,x.day,x.price,x.score,...heads.map((_,i)=>x.scores[i]),x.margin,x.negative,x.grade,phases[x.state],x.updated])];
  const a=document.createElement('a');a.href=URL.createObjectURL(new Blob(['\ufeff'+csv.map(line=>line.map(v=>'"'+(typeof v==='string'&&/^[=+@\-\t\r]/.test(v)?"'":'')+String(v??'').replaceAll('"','""')+'"').join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'}));a.download='全市场研究-'+st.now.slice(0,10)+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000);
 }


 async function pull(force=false){
   clearTimeout(timer);const seq=epoch;
   try{
     st=await api('market/status');if(seq!==epoch||page!=='market')return;
     overview();
     if(force||Date.now()-when>18000||(!rows.length&&st.total)){
       const next=await api('market/list');if(seq!==epoch||page!=='market')return;
       rows=next;when=Date.now();
       const current=q('#mkSector').value;
       q('#mkSector').innerHTML='<option value="">全部行业</option>'+[...new Set(rows.map(r=>r.sector))].sort((a,b)=>a.localeCompare(b,'zh-CN')).map(k=>`<option>${esc(k)}</option>`).join('');
       q('#mkSector').value=current;render();
     }
   }catch(e){if(seq===epoch)q('#mkOverview').textContent=e.message}
   finally{if(page==='market'&&seq===epoch)timer=setTimeout(()=>pull(),6000)}
 }
 async function act(id){
   if(id==='clear'){mode='all';pg=0;for(const s of ['#mkText','#mkSector','#mkMore','#mkExchange'])q(s).value='';render();return}
   if(id==='method')return modal('方法与口径',textBlock(`名录按理杏仁当日上市状态筛选沪深北普通 A 股，再核对腾讯行情简称。ST、*ST、存托凭证和非正常上市标的不进入队列。历史档案按披露日截断，缺失值不补零。

四位分析员使用同一模型分别判断，综合分为四个维度等权平均，100 分为上限。合成稿保留分歧，引用 F1 至 F6 为本地资料，S 为搜索摘要。短稿用于初筛，只有对应的完整研究会进一步核查原文。置信度是资料完整程度的定性判断。引文检查验证编号，数字初检比对数值和四舍五入，无法证明单位、正负号、时间和上下文均正确。

中性及悲观边际 = 1 − 现价 / 对应情景估值。PE、PB 以归母利润和归母净资产近似，使用最新股本。分位按近五年正值样本中小于等于当前值的比例计算，至少 240 日。股息率按最近完整年度已实施税前每股股息除以现价。分红连续性按已确认正分红计算。最大回撤与年化波动使用本地前复权序列，最多五年。五年 ROE、ROIC 为中位数。金融企业需特别核对资本工具与现金流口径。

重点深研从有估值、外部证据和通过数值初检的企业中选最多100家。排序分为综合分×0.65，加中性边际百分点（限制在−20至40）×0.45，加连续盈利年数（最多10），每项风险扣3分（最多15）。前25家列为长期跟踪。单独进入技能库手动执行的任务沿用单篇预算。

按北京时间周一至周五 09:00–12:00、14:00–18:00 暂停新请求，提前一分钟停止派单。全市场账本覆盖试点、简报、检索、重点深研和后续增量研究，累计不重置。本轮结束后仅同步数据，增量付费研究需手动开启。单次请求按较高费率预留，按空闲费率和实际 Token 回执结算，未知费用保留占用。其他页面的独立调用不计入本模块。`));
   if(id==='export')return download();
   if(locked)return;locked=true;
   try{st=await api('market/action',{action:id==='resume'&&!st.profile?'start':id});await pull(true)}catch(e){toast(e.message)}finally{locked=false}
 }
 root.addEventListener('click',e=>{
   const el=e.target.closest('button,tr');if(!el)return;
   const d=el.dataset;
   if(d.mka)return act(d.mka);
   if(d.mkcode)return show(d.mkcode);
   if(d.mkf){mode=d.mkf;pg=0}
   else if(d.mks){dir=sort===d.mks?-dir:-1;sort=d.mks;pg=0}
   else if(d.mkp!=null){pg=+d.mkp;q('.mkStock').scrollIntoView({block:'start'})}
   else return;
   render()
 });
 return Object.assign(()=>{epoch++;layout();pull(true)},{show})
})();
function marketPage(){marketUI()}
