function btRenderScriptDetails(result){
 if(result?.strategy?.id!=='python')return '';
 const logs=result.logs||[],records=result.records||[];
 const logText=typeof logs==='string'?logs:logs.map(x=>typeof x==='string'?x:JSON.stringify(x)).join('\n');
 const entries=Array.isArray(records)?records:Object.entries(records).map(([date,value])=>({date,...value}));
 const fields=[...new Set(entries.flatMap(row=>Object.keys(row).filter(k=>k!=='date')))];
 const table=entries.length?'<div class="bt-table-wrap"><table><thead><tr><th>日期</th>'+fields.map(k=>'<th>'+esc(k)+'</th>').join('')+'</tr></thead><tbody>'+entries.slice(-100).map(row=>'<tr><td>'+esc(row.date)+'</td>'+fields.map(k=>'<td>'+esc(row[k]??'—')+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>':'<p>策略未调用 record()。</p>';
 return '<section class="card bt-result"><h2>Python策略运行记录</h2><p>自定义指标显示最近100日，完整记录见JSON。</p><h3>record() 指标</h3>'+table+'<details open><summary>策略日志</summary><pre>'+esc(logText||'暂无日志')+'</pre></details><details><summary>print() 输出</summary><pre>'+esc(result.stdout||'暂无输出')+'</pre></details><details><summary>本次策略源码</summary><pre>'+esc(result.strategy.source||'')+'</pre></details><details><summary>期末持仓</summary><pre>'+esc(JSON.stringify(result.positions||{},null,2))+'</pre></details></section>';
}
