from engine import *
m=Tape()
print([k for k,q in m.q.items() if (q['pb'] or 3)<2])
for name in ['A1','A2','A3','A4','B1','B2','B3','C1','C2']:
    r=run(m,name)
    log(name, r['nav'][-1],len(r['trades']),r['trades'][:1],max(r['count']),len(r['fails']),len(r['events']),max(np.abs(np.diff(np.log(r['nav'])))),[e for e in r['events'] if e[2]!='分红送转'][:3])
