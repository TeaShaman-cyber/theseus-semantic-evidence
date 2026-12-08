"""Local admission ablation: identical packed graph and freshness checks."""
from pathlib import Path
from statistics import median
from random import Random
from time import perf_counter_ns
from collections import Counter
import json
from admission import Admission
from compact import CompactHistory,PackedDirect
from journal import JournalCache
from cache import ReachCache
from journal_benchmark import run
from compact_benchmark import workloads
from feedback_benchmark import fixtures
from window_benchmark import panel
from experiment import expected

def cases():
    yield from workloads()
    g,p=fixtures()
    for scenario in ('cold','shape','hidden'):
        # Fresh deterministic seed. Session resets, choose individual
        # representative cold and changed sessions, no phase information in engine.
        ss=panel(g,p,scenario,1592051)
        for i in (0,5,9):
            _,ops,_=ss[i]
            yield f'{scenario}:session{i}',g,p,ops

def main():
    rng=Random(15951);rows=[]
    for label,g,p,ops in cases():
        want=expected(g,p,ops)
        variants={
            'set_direct':lambda:ReachCache(g,0,'global',False,p),
            'packed_direct':lambda:PackedDirect(g,p),
            'journal':lambda:JournalCache(g,64,98,'sha',p),
            'compact':lambda:CompactHistory(g,64,32,'sha',p),
            'repeat':lambda:Admission(g,64,32,'sha',p,ghost=128),
            'repeat_or_32':lambda:Admission(g,64,32,'sha',p,ghost=128,threshold=32),
            'repeat_or_128':lambda:Admission(g,64,32,'sha',p,ghost=128,threshold=128),
        }
        times={a:[] for a in variants}
        for _ in range(5):
            order=list(variants);rng.shuffle(order)
            for a in order:
                t=perf_counter_ns();c=variants[a]();setup=perf_counter_ns()-t
                t=0
                for (k,u,d),answer in zip(ops,want):
                    start=perf_counter_ns()
                    if k=='edit':c.replace(u,d);got=None
                    else:got=c.query(u,d)
                    t+=perf_counter_ns()-start
                    assert got==answer
                times[a].append(setup+t)
        for a,f in variants.items():
            _,stats,mem=run(f,ops,want,True)
            rows.append(dict(workload=label,variant=a,median_ns=median(times[a]),samples_ns=times[a],
                queries=sum(k=='query' for k,u,d in ops),stats=stats,memory=mem))
        print(label,{a:round(median(ts)/1e6,3) for a,ts in times.items()},flush=True)
    Path('admission_result.json').write_text(json.dumps(rows,indent=2,sort_keys=True)+'\n')
    print('profiles',len(rows),'query checks',sum(r['queries']*6 for r in rows))
    for a in variants:
        print(a,round(sum(r['median_ns'] for r in rows if r['variant']==a)/1e6,3))
if __name__=='__main__':main()
