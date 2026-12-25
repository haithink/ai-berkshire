"""Offline integration on a temporary SQLite database with synthetic transport only."""
import sys, pathlib, json, time, threading, tempfile, unittest, copy
from datetime import date, timedelta, datetime
from decimal import Decimal as D
from unittest.mock import patch
work=pathlib.Path(__file__).resolve().parent
root=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import server, deep_research as dr, public_finance as f, deep_finance as df,skill_service as service
from research import Issue
today=date.today();end=date(today.year-1,12,31)
q=dict(price=D('4.75'),market_cap=D('475'),change_pct=D('0.1'),pb=D('0.475'),asof=str(today)+' 15:35:00')
r=dict(REPORT_DATE=str(end),REPORT_TYPE='年报',NOTICE_DATE=str(today),TOTAL_SHARE=10**10,BPS=10,EPSJB=1,TOTALOPERATEREVE=10**11,PARENTNETPROFIT=10**10,NETCASH_OPERATE_PK=100)
alt={str(end).replace('-',''):dict(BIZTOTINCO=10**11,PARENETP=10**10)}
hist={today-timedelta(days=i):D('4.75')+D('0.001')*i for i in range(600)}
rows=[dict(year=end.year-i,revenue=1000,profit=100,eps=1,ocf=60)for i in range(5)]
def fake_load(code):
    assert code=='601668'
    return dict(name='中国建筑',code='601668',quote=q,rows=rows,fetched=str(today))
def fake_extra(code):
    target=max(date(y,m,d) for y in (today.year-1,today.year) for m,d in ((3,31),(6,30),(9,30),(12,31)) if date(y,m,d)<=today)
    record={**r,'REPORT_DATE':str(target),'REPORT_TYPE':{3:'一季报',6:'半年报',9:'三季报',12:'年报'}[target.month]}
    return [record,{str(target).replace('-',''):next(iter(alt.values()))},hist,(datetime.now().replace(hour=15),D('4.75')),str(today)]
def vals(k):
    v=dict(subject='中国建筑 601668')
    if k=='earnings-team':v.update(period=f'{end.year} 年报')
    if k=='thesis-drift':v.update(base='中国建筑旧版论点',text='中国建筑新版证据')
    if k=='thesis-tracker':v.update(text='本期回款证据',action='建立基线')
    return dict(engine='deep',skill=k,values=v,web=True,shareDocs=True,attach=True,budget='3.00')
def online(op,body,profile='assistant'):
    assert profile=='assistant'
    if op=='search':
        first='cninfo.com.cn' in body['query']
        y=body['query'].split(' ')[2][:4]
        return dict(results=[dict(title='中国建筑 601668 '+y+'年年度报告',date=str(today),
            url='https://'+('static.cninfo.com.cn' if first else 'www.example.org')+'/file'+str(sum(map(ord,body['query'])))+'.pdf',
            summary='601668 研究模拟材料非真实数据。'*12)])
    if op=='fetch':
        return dict(content=('中国建筑股份有限公司 601668 '+str(today.year)+'年年度报告 '+str(today.year)+'年第一季度报告 '+str(today.year)+'年半年度报告 '+str(today.year)+'年第三季度报告 '+str(end.year)+'年年度报告，模拟测试。')*30)
    assert op=='chat' and body['model']=='deepseek-flash' and body['thinking']['type']=='enabled'
    assert '原版技能方法' in body['messages'][1]['content'] and '模拟测试' in body['messages'][1]['content']
    data='## 一句话结论\n仅为隔离测试\n本期营收：1000 亿元\n本期归母净利润：100 亿元\n快照股价：4.75 元\n'+('仅供模拟的乐观、中性、悲观情景，安全边际及市场容量，样本仅用于测试。[S1] [S2]\n'*22)
    data+='\n商业、财务、行业、风险、评分、局限\n管理层与护城河\n变化与预期\n假设、红线、估值与追踪\n旧版、新版、证据与漂移\n'
    data+='\nTAM_CHECK:100000|0.5|0.1|S2\n'
    return dict(usage=dict(prompt_tokens=55,completion_tokens=45),choices=[dict(finish_reason='stop',message=dict(content=data))])
def reset(path):
    server.DB=path
    assert path.parent.parent==work and path.name=='fake.sqlite'
    server.init()
    server.skills=service.Library(server.db,fake_load,lambda *a:None,server.paid)
    server.skills.restore()
def final(job):
    for _ in range(600):
        status=server.skills.jobs[job]
        if status['status']!='running':return status
        time.sleep(.025)
    raise AssertionError('timeout')
def post(action,**b):return server.post('/api/skills/'+action,b)
class Test(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(dir=work)
        self.addCleanup(self.tmp.cleanup)
        reset(pathlib.Path(self.tmp.name)/'fake.sqlite')
    def check(self,b):
        a=post('prepare',**b)
        self.assertGreater(a['remaining'],0)
        self.assertTrue(a['ready'])
        return a['ticket']
    def runjob(self,t):
        return final(post('run',ticket=t,ack=True)['job'])
    def test_five(self):
        for k,n in zip(dr.ROLES,[5,5,8,3,3]):
            with self.subTest(skill=k):
                key=self.check(vals(k))
                state=self.runjob(key)
                self.assertEqual(state['status'],'done',state)
                self.assertRaises(Issue,post,'run',ticket=key,ack=True)
                x=server.get('/api/report',dict(id=state['report']))
                self.assertEqual(x['usage']['total_tokens'],n*100)
                self.assertEqual(x['usage']['fetches'],1)
                self.assertEqual(x['usage']['searches'],len(x['queries']))
                self.assertTrue(all(a['status']=='done' for a in state['stages']))
                self.assertTrue(all(x['checks'].values()),x['checks'])
                self.assertTrue('通过 3' in x['parts'][2][1],x['parts'][2][1])
                self.assertEqual(x['quality'],'流程完成 · 待复核')
        self.assertEqual(len(server.get('/api/history',{})),5)
        self.assertFalse(dr.recover(server.db))
    def test_locked(self):
        k='investment-team';b=vals(k);t=self.check(b)
        self.assertRaises(Issue,post,'run',ticket=t)
        t=self.check(b)
        with patch.object(dr,'key_profile',return_value=None):
            self.assertRaises(Issue,post,'run',ticket=t,ack=True)
        t=self.check(b);post('discard',ticket=t)
        self.assertRaises(Issue,post,'run',ticket=t,ack=True)
        t=self.check(b);p=server.skills.pending[t][1];server.skills.pending[t]=(0,p)
        self.assertRaises(Issue,post,'run',ticket=t,ack=True)
        self.assertFalse(server.get('/api/history',{}))
        for input in [dict(web=False),dict(attach=False),dict(skill='portfolio-review'),dict(budget=-1),dict(budget='NaN'),
                      dict(shareDocs=False,values=dict(subject='中国建筑 601668',text='资料')),
                      dict(values=dict(subject='中国建筑 601668',focus='持仓成本32元')),dict(values=dict(subject='中国建筑 601668',text='password=demo'))]:
            self.assertRaises(Issue,post,'prepare',**{**b,**input})
    def test_key_change(self):
        t=self.check(vals('investment-team'))
        with patch.object(dr,'key_profile',return_value='dedicated'),patch.object(dr,'invoke') as send:
            self.assertRaises(Issue,post,'run',ticket=t,ack=True)
            send.assert_not_called()
    def test_local_config_failure(self):
        with patch.object(dr,'check_local',return_value='模块加载失败'),patch.object(dr,'invoke') as send:
            preview=post('prepare',**vals('investment-team'))
            self.assertFalse(preview['ready'])
            self.assertRaises(Issue,post,'run',ticket=preview['ticket'],ack=True)
            send.assert_not_called()
        with patch.object(dr,'invoke',side_effect=dr.LocalConfigError('未发送')):
            job=self.runjob(self.check(vals('investment-team')))
            self.assertEqual(job['status'],'failed')
            self.assertEqual(job['usage']['estimated'],'0')
            self.assertEqual(job['usage']['uncertain'],0)
    def test_failures(self):
        for op,reason in [('search','空'),('fetch','错误期间'),('chat','截断')]:
            def broken(a,b,profile):
                if a!=op:return online(a,b)
                if a=='chat':
                    response=online(a,b);response['choices'][0]['finish_reason']='length';return response
                return {'results':[],'content':'错误公司 000000 2022年中报'*100}
            with patch.object(dr,'invoke',broken):
                task=self.runjob(self.check(vals('investment-team')))
                self.assertEqual(task['status'],'failed',task)
                self.assertTrue(any(i['status']=='failed' for i in task['stages']))
                self.assertFalse(server.get('/api/history',{}))
    def test_budget(self):
        b=vals('investment-team');b['budget']='0.01'
        job=self.runjob(self.check(b))
        self.assertEqual(job['status'],'failed')
        self.assertEqual(job['usage']['estimated'],'0.01')
        self.assertEqual(job['usage']['total_tokens'],0)
        self.assertFalse(server.get('/api/history',{}))
    def test_resume(self):
        barrier=threading.Barrier(4,timeout=4)
        def limited(op,body,profile):
            if op=='chat':
                barrier.wait()
                if '独立研究：商业' in str(body):raise Issue('模拟服务中断')
            return online(op,body)
        with patch.object(dr,'invoke',limited):
            job=self.runjob(self.check(vals('investment-team')))
        self.assertEqual(job['status'],'failed',job)
        self.assertEqual(job['usage']['total_tokens'],300,job)
        self.assertEqual(job['usage']['uncertain'],1)
        reset(server.DB)
        self.assertEqual(server.skills.jobs[job['id']]['status'],'failed')
        b=dict(run=job['id'],budget='3')
        data=post('resume',**b)
        second=post('resume',**b)
        self.assertEqual(data['remaining'],2)
        self.assertEqual(data['tools'],0)
        job=self.runjob(data['ticket'])
        self.assertEqual(job['status'],'done',job)
        self.assertEqual(job['usage']['total_tokens'],500)
        self.assertRaises(Issue,post,'run',ack=True,ticket=second['ticket'])
        self.assertEqual(len(server.get('/api/history',{})),1)
    def filings(self):
        url='http://www.cninfo.com.cn/new/disclosure/detail?stockCode=601668&announcementId=1225650391&announcementTime=2026-10-30'
        return [dict(url=url+'#'+str(i),title='中国建筑 2026年第三季度报告',summary='中国建筑 601668 声明，此为测试材料。'*4,date='日期待核') for i in (1,2,3)]
    def test_cninfo(self):
        items=self.filings()
        p=dict(short='中国建筑',code='601668',period='2026-09-30',date='2026-12-19',snapshot='',done={})
        links=dr.clean_results(dict(results=[dict(x,date='') for x in items]),p,True)
        self.assertEqual(len(links),1)
        self.assertNotIn('#',links[0]['url'])
        p['done']['filing']=links
        body='证券代码：601668 中国建筑 2026 年第三季度报告\n'+'模拟测试财报正文。'*100
        with patch.object(dr.filings,'download',side_effect=[None,b'%PDF-']) as get,patch.object(dr.filings,'read_pdf',return_value=body):
            dr.local_filing(dict(p,name='中国建筑 601668'))
            self.assertEqual(get.call_count,2)
        self.assertEqual(links[0]['url'],'https://static.cninfo.com.cn/finalpage/2026-10-31/1225650391.PDF')
        self.assertEqual(p['done']['fetch'],body)
    def test_cninfo_reject(self):
        url=self.filings()[0]['url']
        p=dict(short='中国建筑',code='601668',period='2026-09-30',date='2026-10-30',snapshot='')
        for u in [url.replace('601668','000001'),url.replace('1225650391','000/123'),url.replace('.cn/', '.cn.other.com/'),url.replace('www.', 'user@www.')]:
            self.assertFalse(list(dr.filings.candidates(u,p)))
        self.assertEqual(len(list(dr.filings.candidates(url,p))),1)
        for title in ['证券代码：000001 中国建筑 2026年第三季度报告','601668 2026年第一季度报告','601668 2026年第三季度报告摘要','000001 2026年第三季度报告']:
            self.assertRaises(Issue,dr.extract_filing,dict(title='601668 2026年第三季度报告',content=title+'模拟'*400),p)
        self.assertRaises(Issue,dr.extract_filing,dict(content='601668 2026年第三季度报告'),p)
        with patch.object(dr.filings,'download',return_value=None):
            self.assertRaises(Issue,dr.local_filing,dict(p,done=dict(filing=self.filings())))
    def test_legacy_cninfo_resume(self):
        t=self.check(vals('investment-team'))
        p=server.skills.pending[t][1]
        p.update(run='a'*24,done=dict(filing=self.filings()),errors=dict(fetch='公告正文不可读或仅返回摘要。'),
                 ledger=[dict(key='filing',op='search',cost=5000,ok=True,at='0'),dict(key='fetch',op='fetch',cost=5000,at='1',error='旧错误')])
        p['done']['filing']=[dict(x,url=x['url'].replace('2026-10-30',str(today))) for x in p['done']['filing']]
        server.db('insert into deep_runs values(?,?,?,?)',(p['run'],0,0,dr.encode(p)))
        args=dict(run=p['run'],budget='8')
        body=online('fetch',{})['content']
        with patch.object(dr.filings,'download',return_value=b'%PDF-'),patch.object(dr.filings,'read_pdf',return_value=body),patch.object(dr,'invoke') as invoke:
            a=post('resume',**args)
            self.assertEqual((a['tools'],a['remaining'],a['usage']['estimated']),(4,5,'0.01'))
            self.assertTrue(a['usage']['filingSource'])
            b=post('resume',**args,nextSource=True)
            self.assertEqual(b['tools'],6)
            invoke.assert_not_called()
        self.assertEqual(server.db('select data from deep_runs')[0],dr.encode(p))
        with patch.object(dr,'invoke',side_effect=online) as invoke:
            job=self.runjob(a['ticket'])
            self.assertEqual(job['status'],'done',job)
            self.assertEqual([x.args[0] for x in invoke.call_args_list],['search']*4+['chat']*5)
    def hk_links(self):
        return [dict(url='https://www.cninfo.com.cn/new/disclosure/detail?plate=hke&orgId=9900003904&stockCode=00390&announcementId='+i+'&announcementTime=2026-10-29%2006:44',
                     title=title,summary='中国中铁 00390 '+title+' 公告原文下载，仅供模拟测试。')
                for i,title in [('1225638640','中国中铁股份有限公司2026年第三季度主要经营数据公告'),
                                ('1225645833','截至2026年9月30日止第三季度业绩公告')]]
    def test_ah_index(self):
        p=dict(code='601390',short='中国中铁',period='2026-09-30',date='2026-12-20')
        stock=dict(code=p['code'],category='A股',orgId='9900003904')
        record=dict(secCode=p['code'],orgId=stock['orgId'],announcementId='1225644175',
                    announcementTitle='中国中铁2026年第三季度报告',adjunctUrl='finalpage/2026-10-30/1225644175.PDF')
        rejected=[dict(record,**kwargs) for kwargs in [dict(secCode='00390'),dict(orgId='0000000000'),
            dict(announcementId='1225645833'),dict(announcementTitle='中国中铁2026年第三季度报告摘要'),
            dict(announcementTitle='中国中铁2025年第三季度报告'),dict(announcementTitle='中国中铁2026年第一季度报告'),
            dict(adjunctUrl='https://wrong.example.com/1225644175.PDF'),dict(adjunctUrl='finalpage/2027-10-30/1225644175.PDF')]]
        with patch.object(dr.filings,'_catalog',side_effect=[dict(stockList=[stock]),dict(announcements=rejected+[record])]) as cat:
            got=dr.filings.indexed_reports(p)
            form=cat.call_args.args[0]
            self.assertEqual(form['stock'],'601390,9900003904')
            self.assertEqual(form['category'],'category_sjdbg_szsh')
            self.assertEqual(len(got),1)
            self.assertTrue(got[0]['url'].endswith(record['adjunctUrl']))
        self.assertFalse(dr.clean_results(dict(results=self.hk_links()),p,True))
        valid=dict(url='https://static.cninfo.com.cn/finalpage/2026-10-30/1225644175.PDF',title=record['announcementTitle'],summary='601390 中国中铁 测试材料。'*5)
        got=dr.clean_results(dict(results=self.hk_links()*2+[valid]),p,True)
        self.assertEqual([x['url'] for x in got],[valid['url']])
    def test_ah_resume(self):
        t=self.check(vals('investment-team'))
        p=server.skills.pending[t][1]
        p.update(run='c'*24,code='601390',period='2026-09-30',name='中国中铁 601390',short='中国中铁',
                 done=dict(filing=self.hk_links()),errors=dict(fetch='公告编号或证券代码不匹配，请更换候选。'),
                 ledger=[dict(key='filing',op='search',cost=5000,ok=True,at='0')])
        server.db('insert into deep_runs values(?,?,?,?)',(p['run'],0,0,dr.encode(p)))
        pdf='https://static.cninfo.com.cn/finalpage/2026-10-30/1225644175.PDF'
        body='中国中铁 证券代码：601390 2026年第三季度报告\n'+'模拟材料。'*150
        with patch.object(dr.filings,'indexed_reports',return_value=[dict(url=pdf)]),patch.object(dr.filings,'download',return_value=b'%PDF-') as get,patch.object(dr.filings,'read_pdf',return_value=body),patch.object(dr,'invoke') as invoke:
            a=post('resume',run=p['run'],budget='3')
            self.assertEqual((a['tools'],a['remaining'],a['usage']['estimated']),(4,5,'0.005'))
            get.assert_called_once_with(pdf)
            invoke.assert_not_called()
            self.assertIn(pdf,a['prior'])
            self.assertNotIn('stockCode=00390',a['prior'])
            self.assertEqual(server.db('select data from deep_runs')[0],dr.encode(p))
    def test_ah_fail_closed(self):
        p=dict(code='601390',short='中国中铁',period='2026-09-30',date='2026-12-20',done=dict(filing=self.hk_links()))
        with patch.object(dr.filings,'download') as get:
            self.assertRaises(Issue,dr.local_filing,p)
            get.assert_not_called()
        p['done']['filing']=[]
        with patch.object(dr.filings,'indexed_reports',return_value=[dict(url='https://static.cninfo.com.cn/finalpage/2026-10-30/1225644175.PDF')]),patch.object(dr.filings,'download',return_value=b'%PDF-'),patch.object(dr.filings,'read_pdf',return_value='中国中铁 00390 2026年第三季度报告'*50):
            self.assertRaises(Issue,dr.local_filing,p)
            self.assertNotIn('fetch',p['done'])
    def test_long_roles(self):
        def long(op,body,profile):
            result=online(op,body)
            if op=='chat':
                final='首席' in body['messages'][1]['content'].split('本次唯一任务：')[-1] or '综合前序工作' in body['messages'][1]['content'].split('本次唯一任务：')[-1]
                n=21000 if final else 12500
                self.assertEqual(body['max_tokens'],49152 if final else 32768)
                self.assertEqual(body['thinking']['type'],'enabled')
                result['usage'].update(completion_tokens=n,completion_tokens_details={'reasoning_tokens':8500})
                result['choices'][0]['message']['reasoning_content']='private-internal-test'
            return result
        with patch.object(dr,'invoke',side_effect=long):
            job=self.runjob(self.check(vals('investment-team')))
            self.assertEqual(job['status'],'done',job)
            report=server.get('/api/report',dict(id=job['report']))
            self.assertEqual(report['usage']['completion_tokens'],71000)
            self.assertNotIn('private-internal-test',str(report))
            self.assertEqual([x['reasoning'] for x in report['ledger'] if x['op']=='chat'],[8500]*5)
    def test_old_length_checkpoint(self):
        t=self.check(vals('investment-team'))
        p=server.skills.pending[t][1]
        p.update(run='b'*24,errors={},ledger=[])
        for k,q in p['queries'].items():
            p['done'][k]=dr.clean_results(online('search',dict(query=q)),p,k=='filing')
        p['done']['fetch']=online('fetch',{})['content']
        for i in range(4):
            key='role'+str(i)
            msg='输出被截断或未正常结束，未采纳为完整阶段。'
            p['errors'][key]=msg
            p['ledger'].append(dict(key=key,op='chat',cost=80000,input=16000,output=6000,error=msg,at='0'))
        server.db('insert into deep_runs values(?,?,?,?)',(p['run'],0,0,dr.encode(p)))
        self.assertIn('6,000',dr.progress(p)['stages'][6]['error'])
        with patch.object(dr,'invoke',side_effect=online) as invoke:
            a=post('resume',run=p['run'],budget='8')
            self.assertEqual((a['tools'],a['remaining'],a['usage']['estimated']),(0,5,'0.32'))
            self.assertEqual([s['limit'] for s in a['tasks']],[32768]*4+[49152])
            invoke.assert_not_called()
            job=self.runjob(a['ticket'])
            self.assertEqual(job['status'],'done',job)
            self.assertEqual([x.args[0] for x in invoke.call_args_list],['chat']*5)
            self.assertEqual(job['usage']['completion_tokens'],24225)
    def test_unfinished_responses(self):
        for finish in ('length','content_filter','insufficient_system_resource',None):
            def unfinished(op,body,profile):
                r=online(op,body)
                if op=='chat':
                    r['choices'][0]['finish_reason']=finish
                    r['choices'][0]['message']['content']='partial-rejected'*25
                    r['usage'].update(completion_tokens=32768,completion_tokens_details=dict(reasoning_tokens=19000))
                return r
            with patch.object(dr,'invoke',side_effect=unfinished) as invoke:
                job=self.runjob(self.check(vals('investment-team')))
                self.assertEqual(job['status'],'failed')
                self.assertEqual(sum(x.args[0]=='chat' for x in invoke.call_args_list),4)
                self.assertIn(finish or 'unknown',job['stages'][6]['error'])
                self.assertIn('19,000',job['stages'][6]['error'])
                saved=server.db('select data from deep_runs where id=?',(job['id'],))[0]
                self.assertNotIn('partial-rejected',saved)
                self.assertEqual(len(json.loads(saved)['done']),6)
                self.assertEqual(job['usage']['completion_tokens'],4*32768)
        self.assertFalse(server.get('/api/history',{}))
    def test_capacity(self):
        example=dict(bull_eps='1.25',shares='100000000')
        for text,expected in [('TAM_CHECK:100000|0.5|0.1|S2',True),('TAM_CHECK:1|0.2|0.1|S2',False),
                              ('TAM_CHECK:100000|0.5|0.1|S99',False),('TAM_CHECK:100000|0.5|0|S2',False)]:
            self.assertEqual(df.capacity_test(text,example,5)[0],expected)
    def test_audit(self):
        self.assertEqual(df.audit_report('本期营收：999 亿元',{'本期营收':['20','20']},42)[0],'FAIL')
        self.assertEqual(df.audit_report('仅吹嘘网上已核验，不列明具体数据。',{},0)[0],'REVIEW')
        self.assertEqual(df.audit_report('本期营收：999 万元',{'本期营收':['999','999']},0)[0],'REVIEW')
    def test_partial(self):
        b=vals('investment-team')
        b['values']['focus']='固定三行：激进型、稳健型、保守型。'
        task=self.runjob(self.check(b))
        self.assertEqual(task['quality'],'部分完成')
        report=server.get('/api/report',dict(id=task['report']))
        self.assertIn('三档价格区间未齐',report['gaps'])
    def test_local(self):
        b=vals('investment-team');b.update(engine='local',attach=False)
        x=post('prepare',**b);self.assertEqual(x['report']['engine'],'本地工作底稿')
if __name__=='__main__':
    isolated=patch('local_evidence.available_pdf',return_value=())
    isolated.start()
    local_pe=patch.object(f,'local_history',return_value=None)
    local_pe.start()
    with patch.object(dr.providers,'read',return_value=dr.providers.INITIAL.copy()),patch.object(dr,'official_profile',return_value='assistant'),patch.object(dr.filings,'_catalog',return_value={}),patch.object(dr,'key_profile',return_value='assistant'),patch.object(dr,'check_local',return_value=''),patch.object(dr,'invoke',online),patch.object(f,'directory',lambda:{'601668':'中国建筑'}),patch.object(f,'extras',fake_extra),patch.object(df,'_ttm',lambda *a:D('1')):
        unittest.main(verbosity=2)
