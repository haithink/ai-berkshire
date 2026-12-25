'use strict';
const el = id=>document.getElementById(id), D=JSON.parse(el('data').textContent);
const fmt=(x,d=2)=>x==null?'—':x.toLocaleString('zh-CN',{minimumFractionDigits:d,maximumFractionDigits:d}), pct=(x,d=2)=>x==null?'—':fmt(100*x,d)+'%', pp=x=>(x>0?'+':'')+fmt(x*100)+' 个百分点';
const put=(id,text)=>el(id).innerHTML=text, link=(url,txt)=>'<a href="'+url+'" rel="noreferrer" target="_blank">'+txt+'</a>';
const table=(head,rows,hi=-1)=>'<div class="wrap"><table><thead><tr>'+head.split(' ').map(x=>'<th>'+x+'</th>').join('')+'</tr></thead><tbody>'+rows.map((r,j)=>'<tr class="'+(j===hi?'focus':'')+'">'+r.map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
const card=(title,b,n)=>'<div class="card"><small>'+title+'</small><b>'+b+'</b><em>'+n+'</em></div>';
const F=D.funds, find=code=>F.find(x=>x.code===code), ac=D.account;
el('print').onclick=()=>window.print();
put('label','AI BERKSHIRE　 /　 '+(ac?'个人研究 · 含持仓金额':'红利专题 · 公开基金数据'));
if(ac){
 const ps=ac.positions,tot=ps.reduce((a,t)=>a+t.market_value,0),pnl=ps.reduce((a,t)=>a+t.pnl,0),hk=tot-ps.find(x=>x.code==='510880').market_value;
 put('account','<div class="grid">'+card('三只红利 ETF · 元',fmt(tot),'占全账户 '+pct(tot/ac.nav))+card('持仓浮盈 · 元','+'+fmt(pnl),'按持仓系统的成本口径计算')+card('其中港股红利占比',pct(hk/tot),'占全账户 '+pct(hk/ac.nav))+'</div><section><div class="line"><h2>持仓快照</h2><small>'+ac.snap+'　·　账户总资产 '+fmt(ac.nav)+' 元</small></div>'+table('基金 份额 单位成本 市值 持仓盈亏 账户占比 估算年费',ps.map(t=>[t.code+' '+find(t.code).name,fmt(t.quantity,0),fmt(t.cost_price,4),fmt(t.market_value),fmt(t.pnl),pct(t.market_value/ac.nav),fmt(t.market_value*find(t.code).allin)]))+'<p>按当前市值，510880 与 515180 每年费用相差约 75 元。前者最近 756 日更强，后者在共同上市期更强。若想扩大覆盖范围，可优先考虑把新的 A 股红利预算投向 515180。港股两只合计超过红利份额的一半，新增前先确定希望承担的港股敞口。</p><small>个人浮盈不代表完整持有期含息收益。年费已从基金资产中扣除，不需另付。此文件含个人数据，请留在本机。</small></section>')
}
put('funds',table('基金 跟踪指数 规模 年费率 日均成交(万) 252日收益 最大回撤 756日收益',F.map(f=>[link(f.doc,f.code+' '+f.name),f.target,fmt(f.size),pct(f.allin),fmt(f.amt,0),pct(f.ret252),pct(f.mdd252),pct(f.ret756)])));
put('track','<p>近 756 个交易日，510880 与自身全收益指数的累计差为 <b>'+pp(F[0].gap756)+'</b>，515180 为 <b>'+pp(F[1].gap756)+'</b>。两者年化跟踪误差分别为 '+pct(F[0].te756)+' 和 '+pct(F[1].te756)+'。累计差还受到税费、现金仓位、指数调样及交易等因素影响。</p>');
put('pair',table('基金 起点 截止日 累计收益 年化收益 最大回撤',F.map(f=>{let b=D.comparison[f.code];return [f.code+' '+f.name,b.start,b.end,pct(b.total),pct(b.annual),pct(b.mdd)]})));
put('overlap',D.overlap.map(o=>'<div><h3>'+o.a+' 与 '+o.b+'</h3><b>权重重叠 '+pct(o.ov)+'　·　日收益相关系数 '+fmt(o.corr,3)+'</b><p>各有 '+o.n1+' / '+o.n2+' 只成分股，重合 '+o.num+' 只。前十大权重分别为 '+pct(o.top1)+' 和 '+pct(o.top2)+'。</p></div>').join(''));
function val(){
 const y=+el('window').value, list=D.latest.filter(v=>v.lookback===y);
 const scores=D.names.map(([i,name])=>{
  let t=list.find(v=>v.index===i&&!v.exec),u=list.find(v=>v.index===i&&v.exec);
  let score=t?'<span class="meter"><span style="width:'+100*t.score+'%;background:'+(t.score>=.8?'#b9623d':'#02847a')+'"></span></span>'+fmt(100*t.score,1):'—';
  return [name,fmt(t?.pe),fmt(t?.pb,3),pct(t?.dy),pct(t?.peRank,1),pct(t?.pbRank,1),pct(t?.dyRank,1),u?fmt(u.score*100,1):'—',score]
 });
 put('vals',table('指数 PE PB 股息率 PE分位 PB分位 股息率分位 上月末分数 当前分数',scores));
}
el('window').onchange=val;val();
const labels=D.labels, cases=D.cases;
put('asset',cases.map(c=>'<option value="'+c.case+'">'+c.name+' · '+c.first.slice(0,7)+' 起</option>').join(''));
const byCase=t=>D[t].filter(row=>row.case===el('asset').value);
function render(){
 const id=el('asset').value, c=cases.find(t=>t.case===id), rows=byCase('metrics'),get=k=>rows.find(r=>r.kind===k);
 put('horizon',c.first+' 至 '+c.end+'　·　'+c.y+' 年估值窗口　·　'+(find(c.asset)?'场内含息价格':'全收益指数')+'　·　'+get('hold').months+' 个月度信号');
 put('stats',table('策略 年化收益 最大回撤 平均仓位 年化波动 夏普 末值(元) 交易费(元)',rows.filter(x=>x.capital===100000&&x.kind!=='dca'&&x.kind!=='variable').map(x=>[labels[x.kind],pct(x.annual),pct(x.mdd),pct(x.avg),pct(x.vol),fmt(x.sharpe,3),fmt(x.terminal),fmt(x.fee)]),3));
 let t=get('tactical'),h=get('hold'),b=get('matched');
 put('comment','<div class="note">估值调仓对比持有，年化收益差 '+pp(t.annual-h.annual)+'，最大回撤差 '+pp(t.mdd-h.mdd)+'。与相近平均仓位的固定组合相比，年化收益差 '+pp(t.annual-b.annual)+'。</div>');
 put('dca',table('策略 累计入金(元) XIRR 末值(元) 其中现金(元)',[get('dca'),get('variable')].map(x=>[labels[x.kind],fmt(x.capital,0),pct(x.annual),fmt(x.terminal),fmt(x.cash)])));
 put('fwd',table('分组 窗口数 平均 中位数 上涨比例',byCase('forward').map(r=>[r.label,r.n,pct(r.avg),pct(r.median),pct(r.up,1)])));
 let win=byCase('rolling').filter(r=>r.kind==='tactical'&&r.ref!=='matched');
 put('rolling',win.length?table('区间 对照 胜出次数 胜率',win.map(r=>[r.months/12+' 年',labels[r.ref],r.wins+' / '+r.n,pct(r.rate,1)])):'<p>当前样本不足三个完整年度。</p>');
 put('stress',table('情景 起点 持有 固定75% 估值调仓 调仓回撤 普通定投 估值定投',byCase('sensitivity').map(r=>[r.scenario,r.start,pct(r.hold),pct(r.static),pct(r.timing),pct(r.timingDD),pct(r.dca),pct(r.variable)])));
 plot()
}
function plot(){
 const obj=D.curves[el('asset').value],flow=el('chart').value==='flow',keys=flow?['dca','variable']:['hold','tactical','static'],col=['#235699','#008273','#b3712d'];
 const cvs=el('plot'), ratio=window.devicePixelRatio||1,w=cvs.clientWidth,h=cvs.clientHeight;
 if(!w)return;
 cvs.width=Math.round(w*ratio);cvs.height=Math.round(h*ratio);
 const a=cvs.getContext('2d');a.scale(ratio,ratio);a.font='12px Microsoft YaHei, sans-serif';
 const vals=keys.flatMap(k=>obj[k]),unit=Math.max(1,Math.ceil(Math.max(...vals)/50000)),n=obj.dates.length;
 let x=j=>45+(w-85)*j/(n-1),y=v=>h-32-v/10000/(unit*5)*(h-55);
 for(let k=0;k<=5;k++){const yy=y(k*unit*1e4);a.fillStyle='#52686f';a.textAlign='right';a.fillText(k*unit+'万',40,yy+4);a.beginPath();a.strokeStyle='#e0e9e6';a.moveTo(45,yy);a.lineTo(w-12,yy);a.stroke()}
 let steps=w<530?2:6;a.textAlign='center';for(let k=0;k<=steps;k++){let j=Math.round((n-1)*k/steps);a.fillText(obj.dates[j].slice(0,7),x(j),h-9)}
 keys.forEach((key,k)=>{a.beginPath();a.lineWidth=2.25;a.strokeStyle=col[k];obj[key].forEach((v,j)=>j?a.lineTo(x(j),y(v)):a.moveTo(x(j),y(v)));a.stroke()});
 put('legend',keys.map((k,j)=>'<span style="color:'+col[j]+'">━ '+labels[k]+'　'+fmt(obj[k].at(-1)/10000)+' 万</span>').join(''))
}
function lots(){
 const rows=D.lots.filter(r=>r.capital===+el('capital').value&&r.minimum===+el('minimum').value);
 put('real',table('基金 起点 持有年化 调仓年化 持有回撤 调仓回撤 持有末值 调仓末值 末值差(元)',F.map(f=>{let select=k=>rows.find(r=>r.code===f.code&&r.kind===k),h=select('hold'),t=select('tactical');return [f.code,h.start,pct(h.annual),pct(t.annual),pct(h.mdd),pct(t.mdd),fmt(h.terminal),fmt(t.terminal),fmt(t.terminal-h.terminal)]})))
}
el('asset').onchange=render;el('chart').onchange=plot;el('capital').onchange=el('minimum').onchange=lots;
window.addEventListener('resize',plot);
render();lots();
put('sources',table('基金 产品概要 天天基金 现金派息 历史行情',F.map(f=>[f.code+' '+f.name,link(f.doc,f.docDate),link('https://fund.eastmoney.com/'+f.code+'.html','历史净值'),link('https://fundf10.eastmoney.com/fhsp_'+f.code+'.html','分红拆分'),link('https://finance.sina.com.cn/fund/quotes/'+f.code+'/bc.shtml','新浪财经')])));
