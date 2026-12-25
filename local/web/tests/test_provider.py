"""Isolated desktop and workflow tests. No network or system clipboard."""
from pathlib import Path
import sys, tempfile, unittest, json
from datetime import datetime,timezone
from unittest.mock import patch,Mock
here=Path(__file__).resolve().parent
sys.path[:0]=[str(here),str(Path(__file__).resolve().parents[1])]
import model_settings as m
import deep_test as dt
from research import Issue
import deep_research as deep
class Tests(unittest.TestCase):
 def setUp(self):
    t=tempfile.TemporaryDirectory(dir=here);self.addCleanup(t.cleanup)
    self.path=Path(t.name)
    p=patch.object(m,'FILE',self.path/'test.json');p.start();self.addCleanup(p.stop)
    p=patch.object(m,'TEST_FILE',self.path/'connection.json');p.start();self.addCleanup(p.stop)
    self.cfg=dict(base='https://ai.api.tm',protocol='anthropic',model='deepseek-flash',
        rates=dict(zip(m.RATES,['0.3','1.5','0.6','3'])),tools=True)
 def test_hours(self):
    for hour,minute,expected in [(8,59,'off'),(9,0,'peak'),(11,59,'peak'),(12,0,'off'),(13,59,'off'),(14,0,'peak'),(17,59,'peak'),(18,0,'off')]:
        now=datetime(2026,12,24,hour,minute,tzinfo=m.BJT)
        self.assertEqual(m.period(now.astimezone(timezone.utc)),expected)
        self.assertEqual(m.period(now.replace(day=26)),'off')
    self.assertEqual(m.cost(self.cfg,1000,100,'off'),450)
    self.assertEqual(m.cost(self.cfg,1000,100,'peak'),900)
    self.assertEqual(m.cost(self.cfg,1,0,'off'),1)
 def test_config(self):
    for invalid in ['http://example.org','https://example.org?foo','https://name@example.org','https://example.org/../key','https://api.deepseek.com','https://example.org/#a']:
        with self.assertRaises(Issue):m.parse({**self.cfg,'base':invalid})
    self.assertEqual(m.endpoint(m.parse(self.cfg)),self.cfg['base']+'/v1/messages')
    self.assertEqual(m.endpoint(m.parse({**self.cfg,'protocol':'openai','base':'https://example.org/v1/chat/completions'})),'https://example.org/v1/chat/completions')
    with self.assertRaises(Issue):m.parse({**self.cfg,'rates':{}})
 def test_native_import(self):
    # In an isolated copy, supply a synthetic CC config instead of accessing the clipboard.
    code=m.BRIDGE.read_text(encoding='utf-8-sig')
    obj=dict(env=dict(ANTHROPIC_AUTH_TOKEN='dummy-model-test-000',ANTHROPIC_BASE_URL='https://ai.api.tm',ANTHROPIC_MODEL='deepseek-flash',ANTHROPIC_DEFAULT_SONNET_MODEL='fallback'),includeCoAuthoredBy=False)
    code=code.replace('([Windows.Clipboard]::GetText())',"'"+json.dumps(obj)+"'")
    self.assertNotIn('Clipboard',code)
    code=code.replace('$timer.Start()',"""$timer.Start()
        $win.Opacity=0
        $win.ShowInTaskbar=$false
        $win.Add_ContentRendered({
            if($Operation -eq 'import'){& $handlePaste;if(!$submit.IsEnabled){$win.Close();return}}
            else{$box.Password='test-only-temporary'}
            $submit.RaiseEvent([Windows.RoutedEventArgs]::new([Windows.Controls.Primitives.ButtonBase]::ClickEvent))
        })""").replace('FromSeconds(270)','FromSeconds(6)')
    fake=self.path/'prompt.ps1';fake.write_text(code,encoding='utf-8-sig')
    def change(action,**kw):return m.change(dict(revision=m.read()['revision'],action=action,**kw),'assistant')
    with patch.object(m,'BRIDGE',fake):
        imp=change('import')
        self.assertEqual(set(imp),{'base','protocol','model','ticket'})
        self.assertEqual(imp['base'],self.cfg['base'])
        self.assertFalse(m.FILE.exists())
        with self.assertRaises(Issue):change('apply',custom={**self.cfg,'base':'https://example.org'},ticket=imp['ticket'])
        state=change('apply',custom=self.cfg,ticket=imp['ticket'])
        self.assertEqual(state['custom'],self.cfg)
        self.assertNotIn('dummy-model',m.FILE.read_text())
        self.assertNotIn('sealed',state)
        self.assertTrue(m.bridge('check',m.read()))
        with self.assertRaises(Issue):m.bridge('check',{**m.read(),'custom':{**self.cfg,'base':'https://example.org'}})
        with self.assertRaises(Issue):change('save',custom={**self.cfg,'protocol':'openai'})
        self.assertEqual(change('official')['active'],'official')
        self.assertEqual(change('custom')['active'],'custom')
        self.assertEqual(change('replace',custom=self.cfg)['active'],'custom')
 def test_routing(self):
    profile={'active':'custom','custom':self.cfg,'revision':'1'}
    plan={'provider':self.cfg,'toolProfile':'assistant','providerRevision':'1'}
    body=dict(messages=[dict(role='system',content='S'),dict(role='user',content='Q')],model=self.cfg['model'],max_tokens=128,stream=False)
    out=dict(content=[dict(type='text',text='sample')],stop_reason='end_turn',usage=dict(input_tokens=6,cache_read_input_tokens=5,output_tokens=2))
    official=Mock()
    with patch.object(m,'read',return_value=profile),patch.object(m,'bridge',return_value=out) as bridge:
        result=m.invoke(plan,'chat',body,'assistant',official)
        self.assertEqual(result['usage']['prompt_tokens'],11)
        self.assertEqual(bridge.call_args.args[2]['system'],'S')
        official.assert_not_called()
        m.invoke(plan,'search',{},'assistant',official)
        official.assert_called_once_with('search',{},'assistant')
        self.cfg['tools']=False
        with self.assertRaises(Issue):m.invoke(plan,'fetch',{},'assistant',official)
        profile['revision']='2'
        with self.assertRaises(Issue):m.invoke(plan,'chat',body,'assistant',official)
        self.assertEqual(bridge.call_count,1)
 def test_pipeline(self):
    dt.reset(self.path/'fake.sqlite')
    def bridge(op,raw,body=None):
        if op=='check':return True
        self.assertEqual(op,'chat')
        self.assertEqual(body['model'],'deepseek-flash')
        self.assertNotIn('thinking',body)
        return dict(usage=dict(input_tokens=301,output_tokens=100),stop_reason='end_turn',content=[dict(type='text',text='这是一份模拟测试材料。'*30)])
    profile={'active':'custom','custom':self.cfg,'revision':'1'}
    with patch.object(m,'read',return_value=profile),patch.object(m,'period',return_value='off'),patch.object(m,'bridge',side_effect=bridge),patch.object(deep,'official_profile',return_value='assistant'),patch.object(deep,'check_local',return_value=''),patch.object(deep,'invoke',dt.online),patch.object(dt.f,'directory',lambda:{'601668':'中国建筑'}),patch.object(dt.f,'extras',dt.fake_extra),patch.object(dt.df,'_ttm',lambda *a:dt.D('1')),patch.object(deep.filings,'_catalog',return_value={}),patch('local_evidence.available_pdf',return_value=()),patch.object(dt.f,'local_history',return_value=None):
        p=deep.build(dt.vals('investment-team'),dt.fake_load)
        self.cfg['tools']=False
        self.assertFalse(deep.preview(p)['ready'])
        self.cfg['tools']=True
        preview=deep.preview(p)
        self.assertTrue(preview['ready'])
        self.assertEqual(preview['route'],'https://ai.api.tm/v1/messages')
        deep.confirm(dt.server.db,p,True)
        result=deep.Pipeline(p,dt.server.db,lambda *a:None).run()
        self.assertEqual([x['cost'] for x in result['ledger'] if x['op']=='chat'],[241]*5)
        self.assertNotIn('sealed',json.dumps(p))
 def test_connection_saved_config(self):
    raw=dict(active='custom',custom=self.cfg,revision='1',sealed='synthetic-encrypted-key')
    out=dict(usage=dict(input_tokens=301,output_tokens=100),stop_reason='end_turn',content=[dict(type='text',text='OK')])
    with patch.object(m,'read',return_value=raw),patch.object(m,'period',return_value='off'),patch.object(m,'bridge',return_value=out) as send:
        result=m.test_connection(dict(revision='1'),'assistant')['connectionTest']
        self.assertTrue(result['ok'])
        self.assertEqual(result['cost'],'0.000241')
        self.assertEqual(result,m.status('assistant')['connectionTest'])
        self.assertNotIn('synthetic-encrypted-key',json.dumps(result))
        self.assertEqual(send.call_count,1)
        self.assertEqual(send.call_args.args[0],'test')
        self.assertEqual(send.call_args.args[2]['messages'],[{'role':'user','content':'Reply exactly OK.'}])
        self.assertEqual(send.call_args.args[2]['max_tokens'],64)
        raw['revision']='2'
        self.assertIsNone(m.status('assistant')['connectionTest'])
        with self.assertRaises(Issue):m.test_connection(dict(revision='1'),'assistant')
        self.assertEqual(send.call_count,1)
 def test_connection_official_and_failures(self):
    raw=dict(active='official',revision='initial',custom=None)
    out=dict(usage=dict(prompt_tokens=4,completion_tokens=1),choices=[dict(finish_reason='stop',message=dict(content='OK'))])
    with patch.object(m,'read',return_value=raw),patch.object(deep,'invoke',return_value=out) as send:
        result=m.test_connection(dict(revision='initial'),'assistant')['connectionTest']
        self.assertTrue(result['ok'])
        self.assertEqual(send.call_args.args[0],'test')
        self.assertEqual(send.call_args.args[1]['thinking'],{'type':'disabled'})
        with self.assertRaises(Issue):m.test_connection(dict(revision='initial'),None)
        send.assert_called_once()
    raw=dict(active='custom',custom=self.cfg,revision='1',sealed='fake')
    with patch.object(m,'read',return_value=raw),patch.object(m,'bridge',side_effect=Issue('第三方平台请求失败（401），密钥无效或已过期。')) as send:
        result=m.test_connection(dict(revision='1'),'assistant')['connectionTest']
        self.assertFalse(result['ok'])
        self.assertIn('401',result['message'])
        self.assertIsNone(result['cost'])
        send.assert_called_once()
 def test_connection_incomplete_output(self):
    raw=dict(active='custom',custom={**self.cfg,'protocol':'openai'},revision='1',sealed='fake')
    for content,reason,usage in [('OK','length',{'prompt_tokens':8,'completion_tokens':64}),('OK','stop',{}),('','stop',{'prompt_tokens':8,'completion_tokens':64})]:
        response=dict(choices=[dict(message=dict(content=content),finish_reason=reason)],usage=usage)
        with patch.object(m,'read',return_value=raw),patch.object(m,'bridge',return_value=response) as send:
            result=m.test_connection(dict(revision='1'),'assistant')['connectionTest']
            self.assertFalse(result['ok'])
            self.assertEqual(result['state'],'warning')
            send.assert_called_once()
if __name__=='__main__':unittest.main(verbosity=2)
