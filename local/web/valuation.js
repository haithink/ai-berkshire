'use strict';
const Valuation = (() => {
 const zones=['深度低估','低估','合理','偏高','高估'];
 const scenes=['保守','中性','乐观'];
 const money=x=>num(x,' 元');
 const margin=v=>Number.isFinite(v.margin)?'安全边际 '+signed(v.margin,'%'):'不计算安全边际';
 const rank=x=>num(x?.rank,'%',1);
 const basis=v=>v.basis&&v.cheap!=null?v.basis+' 分位 '+rank(v[v.basis.toLowerCase()]):'';
 const stat=(v,k)=>k.toUpperCase()+' '+num(v[k]?.value,' 倍',3)+' · 分位 '+rank(v[k]);
 const range=(v,i)=>i===0?'＜'+num(v.cuts[0]):i===4?'≥'+num(v.cuts[3]):num(v.cuts[i-1])+' – '+num(v.cuts[i]);
 const headline=v=>[v.zone,v.values?'中性 '+money(v.values[1]):'',v.margin!=null?margin(v):'',v.price?'参考价 '+money(v.price):''].filter(Boolean).join('　');
 function notes(v){
  const out=[];
  if(v.history)out.push(`理杏仁本地数据 · 财报期 ${v.period}，披露 ${v.filing}。申万行业分类 ${v.industryDay}。估值样本 ${v.since} 至 ${v.history}。`);
  if(v.pe&&v.pb)out.push(`近五年只取正倍数，PE 共 ${v.pe.n} 日，PB 共 ${v.pb.n} 日。分位为不高于当前倍数的比例，少于 240 日或当前倍数非正时不显示。历史低分位不等于有安全边际。`);
  if(v.cuts)out.push('安全边际 = 1 − 现价 ÷ 中性估值。五档按中性估值的 75%、90%、110%、125% 划分，分界价四舍五入至分，等于分界价时归入右档。');
  if(v.values&&!v.cuts)out.push('置信度低，仅供压力测试，不分档，不参与安全边际排名。');
  return out.concat(v.inputs||[],v.calc||[]);
 }
 function plain(v){
  return ['【本地估值附页 · '+v.code+'】按阅读时可用数据测算，独立于原研报。',v.method,headline(v),
   v.values&&scenes.map((s,i)=>s+' '+money(v.values[i])).join(' / '),
   v.cuts&&zones.map((z,i)=>z+' '+range(v,i)).join('，')+' 元',
   v.price&&[v.source,v.asof,stat(v,'pe'),stat(v,'pb')].join(' · '),
   '置信度 '+(v.confidence||'不足'),...(v.warnings||[]),v.risk,...notes(v),
   v.calculated&&'本地模型 v'+v.version+' · '+v.calculated,'模型假设仅供研究，情景价不代表收益承诺。','【附页结束】'].filter(Boolean).join('\n');
 }
 function card(v,place='portfolio'){
  if(!v)return '';
  const compact=place==='library', privateCost=place!=='portfolio'&&Number.isFinite(v.cost);
  const details=notes(v);
  return `<details class="lv" data-stock="${esc(v.code)}" ${compact?'':'open'}>
    <summary><strong>${place==='portfolio'?'行业估值':'本地估值附页'}</strong><span class="lv-tag" data-zone="${esc(v.zoneIndex)}">${esc(v.zone)}</span>
    <span>${v.values?'中性 '+money(v.values[1]):''}</span><b>${v.margin!=null?margin(v):''}</b><span>${v.price?'参考价 '+money(v.price):''}</span>${compact&&v.asof?`<span>${esc(v.asof.slice(0,10))}</span>`:''}
    <span class="lv-toggle">详情</span></summary>
    <div class="lv-inner">
    <div class="lv-line"><b>${esc(v.method||v.code)}</b><span>置信度 · ${esc(v.confidence||'不足')}</span></div>
    ${v.price?`<div>${esc(v.source)} ${esc(v.asof)}${privateCost?`<span class="lv-private">　持仓成本 ${num(v.cost,' 元',4)}</span>`:''}</div>`:''}
    ${v.values?`<div class="lv-values">${scenes.map((s,i)=>`<div>${s}<strong>${money(v.values[i])}</strong></div>`).join('')}</div>`:''}
    ${v.cuts?`<div class="lv-zones" aria-label="估值五档，单位元">${zones.map((s,i)=>`<div aria-current="${v.zoneIndex===i}">${s}<span>${range(v,i)}</span></div>`).join('')}</div><div>区间含下限、不含上限，单位为元。安全边际 = 1 − 现价 ÷ 中性估值。</div>`:''}
    ${v.pe&&v.pb?`<div class="lv-line lv-stats"><span>${stat(v,'pe')}</span><span>${stat(v,'pb')}</span></div>`:''}
    ${v.warnings?.length?`<div class="lv-alert">${v.values?'仅供压力测试，不参与安全边际排名。':''}${v.warnings.map(esc).join(' ')}</div>`:''}
    ${v.risk?`<div><b>重估条件</b>　${esc(v.risk)}</div>`:''}
    ${details.length?`<details class="lv-method"><summary>估值依据、假设与数据日期</summary><ul>${details.map(x=>`<li>${esc(x)}</li>`).join('')}</ul></details>`:''}
    <div class="lv-end">按阅读时可用数据独立测算，与原研报策略分开。${v.calculated?'本地模型 v'+esc(v.version)+' · '+esc(v.calculated):''}</div>
    </div></details>`;
 }
 function row(v){
  if(!v)return '';
  return `<small class="lv-row">${esc(v.zone)}${v.margin!=null?' · 边际 '+signed(v.margin,'%'):''}${basis(v)?'　'+esc(basis(v)):''}</small>`;
 }
 return {card,row,plain};
})();
window.addEventListener('beforeprint',()=>{
 document.querySelectorAll('#paper .lv:not([open]),#paper .lv-method:not([open])').forEach(el=>{el.dataset.openPrint='1';el.open=true});
});
window.addEventListener('afterprint',()=>{
 document.querySelectorAll('[data-open-print]').forEach(el=>{el.open=false;delete el.dataset.openPrint});
});
