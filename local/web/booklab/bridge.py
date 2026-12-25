"""Fixed local experiments. No uploaded scripts, command strings or arbitrary paths."""
from pathlib import Path
import re,sys,threading,subprocess,json,zipfile
HERE=Path(__file__).resolve().parent
OUT=Path('D:/InvestmentData/Backtests/BookLab')
def render(root,offline):
    html=(HERE/'template.html').read_text(encoding='utf8')
    scripts='' if offline else '<link rel="stylesheet" href="/opportunities.css"><script src="/opportunities.js"></script>'
    for k in ['draw','view']:
        if offline:scripts+='<script>\n'+(HERE/(k+'.js')).read_text(encoding='utf8')+'\n</script>'
        else:scripts+=f'<script src="/booklab/{k}.js"></script>'
    content=(root/'results.json').read_text(encoding='utf8').replace('<','\\u003c')
    return html.replace('__SCRIPTS__',scripts).replace('__DATA__',content).encode()
def publish(root):
    # Publish only after all artifacts are complete.
    tmp=root/'bundle.part'
    with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as z:
        for f in sorted(HERE.iterdir()):
            if f.suffix in ('.py','.js','.html','.md') and f.stem!='smoke':z.write(f,'booklab/'+f.name)
        for f in sorted(root.glob('*.csv')):z.write(f,'tables/'+f.name)
    tmp.replace(root/'bundle.zip')
    tmp=root/'report.part'
    tmp.write_bytes(render(root,True))
    tmp.replace(root/'report.html')

class Books:
    def __init__(self):
        self.lock=threading.RLock()
        self.worker=None
        self.note=''
    def list(self):
        return sorted([p.parent.name for p in OUT.glob('*/report.html') if re.fullmatch(r'\d{8}-\d{6}',p.parent.name)],reverse=True)
    def status(self):
        with self.lock:
            if self.worker and self.worker.poll() is not None:
                self.note='回测完成' if self.worker.returncode==0 else '回测中断，请查看本地 BookLab/run.log'
                self.worker=None
            return dict(ids=self.list(),busy=self.worker is not None,note=self.note)
    def start(self,body):
        if not isinstance(body,dict) or type(body.get('year')) is not int or type(body.get('cap')) is not int or body['year'] not in (2013,2019,2020,2024) or body['cap'] not in (300000,1000000,3000000):
            raise ValueError('回测参数无效')
        with self.lock:
            if self.status()['busy']:raise ValueError('已有四书回测任务')
            with (OUT/'run.log').open('ab') as f:
                self.worker=subprocess.Popen([sys.executable,'-B','-E','-s','-u','-X','utf8',str(HERE/'runner.py'),str(body['year']),str(body['cap'])],cwd=HERE,stdin=subprocess.DEVNULL,stdout=f,stderr=f,creationflags=subprocess.CREATE_NO_WINDOW)
            self.note='正在本地计算，完成后可查看新报告'
            return self.status()
    def serve(self,path,query):
        if path in ['/booklab/view.js','/booklab/draw.js']:
            return (HERE/path.split('/')[-1]).read_bytes(),'application/javascript; charset=utf-8'
        ids=self.list()
        rid=query.get('id',ids[0] if ids else '')
        if rid not in ids:raise ValueError('回测报告未找到')
        root=OUT/rid
        if path=='/booklab':return render(root,False),'text/html; charset=utf-8'
        if path=='/booklab/download' and query.get('type') in ('html','zip'):
            return (root/('report.html' if query['type']=='html' else 'bundle.zip')).read_bytes(),'application/octet-stream'
        raise ValueError('资源不存在')
books=Books()
