"""Separate effects of dormant history, smaller exact ghost and fingerprint ghost."""
from pathlib import Path
from statistics import median
from random import Random
from time import perf_counter_ns
import json
from admission_benchmark import cases
from lazy_journal import LazyJournal
from feedback_benchmark import fixtures
from window_benchmark import panel
from dormant import Dormant,FingerprintAdmission
from compact import CompactHistory,PackedDirect
from journal import JournalCache
from cache import ReachCache
from journal_benchmark import run
from experiment import expected

def workloads():
    yield from cases()
    from dormant_benchmark import workloads as previous
    # Retain exact previous workloads, including both idle controls.
    yield from (row for row in previous() if row[0].startswith('idle-'))
    g,p=fixtures()
    for scenario in ('cold','shape','hidden'):
        ss=panel(g,p,scenario,1592053)
        for i in (0,5,9):
            _,ops,_=ss[i]
            yield f'fresh-{scenario}:session{i}',g,p,ops

def main():
    rng=Random(15953);rows=[]
    for label,g,p,ops in workloads():
        want=expected(g,p,ops)
        variants={
            'set_direct':lambda:ReachCache(g,0,'global',False,p),
            'packed_direct':lambda:PackedDirect(g,p),
            'journal':lambda:JournalCache(g,64,98,'sha',p),
            'compact':lambda:CompactHistory(g,64,32,'sha',p),
            'dormant_compact16':lambda:Dormant(g,64,32,'sha',p,ghost=16),
            'lazy_always':lambda:LazyJournal(g,64,98,'sha',p),
            'hit_always':lambda:LazyJournal(g,64,98,'sha',p,hit_only=True),
            'lazy_repeat16':lambda:LazyJournal(g,64,98,'sha',p,ghost=16),
            'hit_repeat16':lambda:LazyJournal(g,64,98,'sha',p,ghost=16,hit_only=True),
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
    Path('lazy_journal_result.json').write_text(json.dumps(rows,indent=2,sort_keys=True)+'\n')
    print('profiles',len(rows),'query checks',sum(r['queries']*6 for r in rows))
    for a in variants:
        xs=[r for r in rows if r['variant']==a]
        print(a,'total ms',round(sum(r['median_ns'] for r in xs)/1e6,3),
              'hits',sum(r['stats'].get('hits',0) for r in xs),
              'dormant edits',sum(r['stats'].get('dormant_edits',0) for r in xs),
              'median total peak bytes',median(r['memory']['baseline_bytes']+r['memory']['peak_growth_bytes'] for r in xs))
if __name__=='__main__':main()
