from common import *
def build(force=False):
    d=connect()
    def cache(name,dirs,fields,filter='',start='1990'):
        f=CACHE/(name+'.parquet')
        if f.exists() and not force:return
        log('start',name)
        sources=','.join("'"+(P/k).as_posix()+"/*.parquet'" for k in dirs.split())
        sql=f"""select regexp_extract(filename,'([0-9]{{6}})[.]parquet$',1) as code, day::date as dt,{fields}
        from read_parquet([{sources}],filename=true) where day>='{start}-01-01' {filter}"""
        tmp=f.with_suffix('.part')
        d.execute(f"copy ({sql}) to '{tmp.as_posix()}' (format parquet,compression zstd)")
        tmp.replace(f)
        log(name,d.execute(f'select count(*),count(distinct code),max(dt) from {tab(name)}').fetchone())
    def cols(s):
        return ','.join(f"try_cast(body->>'$.{a}' as double) as {b}" for a,b in [i.split(':') for i in s.split()])
    cache('bars','candlestick retired-price',cols('open:o high:h low:l close:c volume:v change:chg complexFactor:cf'),start='2003')
    cache('val','fundamental value-core',cols('mc:mc pe_ttm:pe pb:pb'),start='2002')
    cache('fs','fs fs-core',cols('q.bs.toe.t:eq q.ps.npatoshopc.t:profit')+",try_cast(left(body->>'reportDate',10) as date) as pub")
    cache('div','dividend',cols('dividend:dv dividendAmount:amt bonusSharesFromProfit:bonus bonusSharesFromCapitalReserve:cap')+",try_cast(left(body->>'exDate',10) as date) as ex,try_cast(left(body->>'fsEndDate',10) as date) as period_end,try_cast(left(body->>'paymentDate',10) as date) as pay","and (body->>'status')='implemented'")
    cache('ind','history-industries',"body->>'name' as sector,body->>'source' as src","and (body->>'source') in ('sw','sw_2021') and right(body->>'stockCode',4)='0000'")
    cache('profile','profile',"body->>'historyStockNames' as hist")
    d.close()
if __name__=='__main__':build('--force' in sys.argv)
