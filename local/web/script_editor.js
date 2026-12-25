// Programmable-strategy UI integration by Codex; existing backtest UI originated from DeepSeek.
const BT_SCRIPT_SAMPLE = `from jqdata import *
import numpy as np

def initialize(context):
    g.days = 0
    log.info('均线组合策略初始化')

def handle_data(context, data):
    g.days += 1
    codes = context.params['codes']
    budget = context.portfolio.total_value * 0.90 / len(codes)
    for code in codes:
        if get_current_data()[code].paused:
            continue
        bars = attribute_history(code, 60, fields=['close'], df=False)
        prices = bars['close']
        if len(prices) < 60:
            continue
        fast = float(np.mean(prices[-20:]))
        slow = float(np.mean(prices))
        order_target_value(code, budget if fast > slow else 0)
    record(equity=context.portfolio.total_value)
`;

function btScriptEditor(){
  let draft=null;try{draft=JSON.parse(localStorage.getItem('brk:python-draft'));}catch(_){}
  return `<section id="btScriptPanel"><div class="bt-editor-heading"><h3>Python策略编辑器</h3><span>日线事件驱动 · 最多20只A股 · pandas / NumPy</span></div>
  <p class="bt-hint">仅运行你信任的Python代码。策略在独立进程中限时执行，拥有当前Windows用户权限，不是安全沙箱。代码及数据保存在本机，运行不调用模型。</p>
  <label>策略名称<input name="script_name" maxlength="80" value="${esc(draft?.name||'我的均线组合策略')}"></label>
  <label>策略源码<textarea name="source" id="btSource" spellcheck="false" maxlength="64000" rows="24">${esc(draft?.source||BT_SCRIPT_SAMPLE)}</textarea></label>
  <div class="bt-actions"><button type="button" id="btSaveScript">保存新版本</button><select id="btScriptList" aria-label="已保存策略"><option value="">选择已保存版本</option></select><button type="button" id="btLoadScript">打开策略</button><button type="button" id="btDownloadScript">导出.py</button><button type="button" id="btImportScript">导入.py</button><input type="file" id="btPythonFile" accept=".py,text/x-python" hidden><button type="button" id="btTemplate">载入均线示例</button></div>
  <details class="bt-api"><summary>Python API与运行时点</summary><p><code>initialize(context)</code> 初始化；<code>handle_data(context, data)</code> 每日收盘回调。<code>g</code> 保存本次运行状态。</p>
  <p><code>attribute_history(code, 60, fields=['close'], df=False)</code> 返回字段到列表的映射；df=True 返回 pandas DataFrame。<code>history()</code>、<code>get_price()</code> 仅可查询当前可见日期及之前的本地日线。</p>
  <p><code>order_target_value(code, value)</code> 目标市值；<code>order_value(code, value)</code> 增减金额；<code>order(code, amount)</code> 增减股数；<code>order_target(code, amount)</code> 目标股数。收盘信号在下一可用交易日开盘尝试成交。</p>
  <p><code>context.portfolio.total_value / available_cash / positions</code> 查询模拟组合；<code>get_current_data()</code> 查询当日可见行情；<code>record(name=value)</code> 记录指标；<code>log.info()</code> 记录日志。</p>
  <p>借鉴聚宽常见接口，不保证现有聚宽代码直接兼容。暂不支持分钟线、实时行情、财务因子选股、盘中调度或ETF。超时、异常和停止均保留任务记录。</p></details></section>`;
}

const btScripts=(()=>{
  const $=s=>document.querySelector('#backtest '+s);
  const note=msg=>{const el=$('#btStatus');if(el)el.textContent=msg;};
  const draft=()=>{try{localStorage.setItem('brk:python-draft',JSON.stringify({source:$('#btSource')?.value||'',name:$('[name=script_name]')?.value||''}));}catch(_){}};
  const refresh=()=>api('backtest/scripts').then(rows=>{const select=$('#btScriptList');if(select)select.innerHTML='<option value="">选择已保存版本</option>'+rows.map(x=>'<option value="'+esc(x.id)+'">'+esc(x.name)+' · '+esc(x.created)+'</option>').join('');}).catch(e=>note(e.message));
  const mode=()=>{const on=$('[name=strategy]')?.value==='python';const panel=$('#btScriptPanel');if(panel)panel.hidden=!on;for(const name of ['fast','slow','lookback','atr_multiple']){const input=$('[name='+name+']');if(input)input.closest('label').hidden=on;}const source=$('#btSource');if(source)source.disabled=!on;};
  const save=async()=>{draft();const init=await api('init');key=init.key;const r=await api('backtest/script',{name:$('[name=script_name]').value,source:$('#btSource').value});await refresh();$('#btScriptList').value=r.id;note('策略已保存为新版本。');};
  const click=async id=>{try{
    if(id==='btSaveScript'){await save();return true;}
    if(id==='btLoadScript'){const selected=$('#btScriptList').value;if(!selected){note('请先选择已保存版本。');return true;}const r=await api('backtest/script?id='+encodeURIComponent(selected));$('#btSource').value=r.source;$('[name=script_name]').value=r.name;draft();note('已载入策略。');return true;}
    if(id==='btTemplate'){const editor=$('#btSource');if(editor.value.trim()&&editor.value!==BT_SCRIPT_SAMPLE)await save();editor.value=BT_SCRIPT_SAMPLE;draft();note('已载入示例，之前的非空策略已保存为版本。');return true;}
    if(id==='btDownloadScript'){const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([$('#btSource').value],{type:'text/x-python;charset=utf-8'}));a.download=($('[name=script_name]').value||'strategy').replace(/[\\/:*?"<>|]/g,'_')+'.py';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);return true;}
    if(id==='btImportScript'){$('#btPythonFile').click();return true;}
  }catch(e){note(e.message);return true;}return false;};
  const bind=()=>{const root=document.querySelector('#backtest');if(!root||root.dataset.scriptBound)return;root.dataset.scriptBound='1';root.addEventListener('input',e=>{if(['source','script_name'].includes(e.target.name))draft();});root.addEventListener('change',async e=>{if(e.target.name==='strategy')mode();if(e.target.id==='btPythonFile'){const f=e.target.files?.[0];if(!f)return;if(f.size>256000){note('文件过大，源码最多64000字符。');return;}const text=await f.text();if(text.length>64000){note('源码超过64000字符。');return;}$('#btSource').value=text;$('[name=script_name]').value=f.name.replace(/\.py$/i,'').slice(0,80);draft();note('已导入本地策略，请检查后运行。');e.target.value='';}});};
  return {click,refresh,mode,bind,draft};
})();
