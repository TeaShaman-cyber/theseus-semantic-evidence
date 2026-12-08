"""Separate effects of dormant history, smaller exact ghost and fingerprint ghost."""
from pathlib import Path
from statistics import median
from random import Random
from time import perf_counter_ns
import json
from admission_benchmark import cases
from admission import Admission
from dormant import Dormant,FingerprintAdmission
from compact import CompactHistory,PackedDirect
from journal import JournalCache
from cache import ReachCache
from journal_benchmark import run
from experiment import expected

def workloads():
    yield from cases()
    for burst in (False,True):
        g={str(i):set() for i in range(256)};p=set(g)
        ops=[]
        for i in range(512):
            u=str(i%256);v=str((i+1)%256)
            ops.append(('edit',u,frozenset({v}) if i<256 else frozenset()))
            if burst and i>=384:
                ops.append(('query','0',frozenset()))
            else:
                ops.append(('query',u,frozenset({str(128+(i//256))})-{u}))
        yield 'idle-burst' if burst else 'idle-unique',g,p,ops

def main():
    rng=Random(15952);rows=[]
    for label,g,p,ops in workloads():
        want=expected(g,p,ops)
        variants={
            'set_direct':lambda:ReachCache(g,0,'global',False,p),
            'packed_direct':lambda:PackedDirect(g,p),
            'journal':lambda:JournalCache(g,64,98,'sha',p),
            'compact':lambda:CompactHistory(g,64,32,'sha',p),
            'repeat128':lambda:Admission(g,64,32,'sha',p,ghost=128),
            'dormant128':lambda:Dormant(g,64,32,'sha',p,ghost=128),
            'dormant16':lambda:Dormant(g,64,32,'sha',p,ghost=16),
            'tag16':lambda:FingerprintAdmission(g,64,32,'sha',p,slots=16),
            'tag64':lambda:FingerprintAdmission(g,64,32,'sha',p,slots=64),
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
    Path('dormant_result.json').write_text(json.dumps(rows,indent=2,sort_keys=True)+'\n')
    print('profiles',len(rows),'query checks',sum(r['queries']*6 for r in rows))
    for a in variants:
        xs=[r for r in rows if r['variant']==a]
        print(a,'total ms',round(sum(r['median_ns'] for r in xs)/1e6,3),
              'hits',sum(r['stats'].get('hits',0) for r in xs),
              'dormant edits',sum(r['stats'].get('dormant_edits',0) for r in xs),
              'median total peak bytes',median(r['memory']['baseline_bytes']+r['memory']['peak_growth_bytes'] for r in xs))
if __name__=='__main__':main()
