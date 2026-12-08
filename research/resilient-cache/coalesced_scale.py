"""Synthetic size sweep: same disjoint writes, costly chain reachability."""
from statistics import median
from random import Random
from pathlib import Path
import json
from cache import ReachCache
from journal import JournalCache
from ablation import EagerPacked, RevisionPacked
from coalesced import CoalescedCache
from journal_benchmark import run
from experiment import expected

def panel(n,k):
    g={f'n{i:05}':{f'n{i+1:05}'} if i+1<n else set() for i in range(n)}
    p={'n00000',f'n{n-1:05}'}
    g.update({f'x{i}':set() for i in range(k+1)})
    ops=[('query','n00000',frozenset())]
    for i in range(512):
        u=f'x{i%k}'
        ops.append(('edit',u,frozenset({f'x{k}'}) if (i//k)%2==0 else frozenset()))
        if i%64==63:ops.append(('query','n00000',frozenset()))
    return g,p,ops

def main():
    rows=[];rng=Random(159)
    for n in (256,1024,4096):
        for k in (1,8,64):
            g,p,ops=panel(n,k);want=expected(g,p,ops)
            variants={
                'direct':lambda:ReachCache(g,0,'global',False,p),
                'eager':lambda:EagerPacked(g,64,32,'sha',p),
                'journal32':lambda:JournalCache(g,64,32,'sha',p),
                'revision':lambda:RevisionPacked(g,64,32,'sha',p),
                'coalesced8':lambda:CoalescedCache(g,64,8,'sha',p),
                'coalesced32':lambda:CoalescedCache(g,64,32,'sha',p),
            }
            times={v:[] for v in variants}
            for _ in range(5):
                order=list(variants);rng.shuffle(order)
                for v in order:
                    t,stats,_=run(variants[v],ops,want);times[v].append(t)
            for v,ts in times.items():
                _,stats,mem=run(variants[v],ops,want,True)
                rows.append(dict(chain=n,distinct_sources=k,variant=v,median_ns=median(ts),
                                 samples_ns=ts,stats=stats,memory=mem))
            print(n,k,{v:round(median(ts)/1e6,3) for v,ts in times.items()},flush=True)
    Path('coalesced_scale_result.json').write_text(json.dumps(rows,indent=2,sort_keys=True)+'\n')
    print('profiles',len(rows),'verified_queries',len(rows)*9*6)
if __name__=='__main__':main()
