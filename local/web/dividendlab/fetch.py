"""Optional refresh of public inputs in a NEW directory. Does not read portfolio or call paid APIs."""
import json,re,sys,urllib.request as rq,time
from pathlib import Path
def get(url):
    req=rq.Request(url,headers={'User-Agent':'Mozilla/5.0','Referer':'https://fundf10.eastmoney.com/'})
    with rq.urlopen(req,timeout=15) as f:return f.read().decode('utf-8-sig')
def fetch(dest):
    dest.mkdir(parents=True,exist_ok=False)
    for c,doc in [('510880','AN202606181823672817'),('515180','AN202611171831794202'),('159569','AN202612241833101659'),('513830','AN202606241823816495')]:
        sym=('sh' if c[0]=='5' else 'sz')+c
        for key,url in [('nav',f'https://fund.eastmoney.com/pingzhongdata/{c}.js'),('div',f'https://fundf10.eastmoney.com/fhsp_{c}.html'),('daily',f'https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData?symbol={sym}&scale=240&ma=no&datalen=3000'),('fees','https://np-cnotice-fund.eastmoney.com/api/content/ann?art_code='+doc+'&client_source=web&page_index=1')]:
            text=get(url)
            if key=='fees':
                data=json.loads(text)['data']
                text=' '.join(data['notice_content'].split())
                (dest/(c+'all')).write_text(json.dumps({'Data':[{'ID':doc,'TITLE':data['notice_title'],'PUBLISHDATEDesc':data['notice_date'][:10]}]},ensure_ascii=False),'utf8')
            (dest/(c+key)).write_text(text,'utf8')
            time.sleep(.5)
if __name__=='__main__':fetch(Path(sys.argv[1]))
