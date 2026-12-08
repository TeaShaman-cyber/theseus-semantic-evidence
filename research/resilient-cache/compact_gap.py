"""Longer inter-query gap control, same 400-byte history cap."""
from pathlib import Path
from statistics import median
from random import Random
import json
from cache import ReachCache
from journal import JournalCache
from ablation import EagerPacked
from coalesced import CoalescedCache
from compact import CompactHistory,PackedDirect
from journal_benchmark import run
from experiment import expected
from coalesced_scale import panel

def main():
    rows=[];rng=Random(159)
    for k in (1,8,64):
        g,p,_=panel(4096,k)
        ops=[('query','n00000',frozenset())]
        for i in range(2048):
            u=f'x{i%k}'
            ops.append(('edit',u,frozenset({f'x{k}'}) if (i//k)%2==0 else frozenset()))
            if i%256==255:ops.append(('query','n00000',frozenset()))
        want=expected(g,p,ops)
        variants={
            'set_direct':lambda:ReachCache(g,0,'global',False,p),
            'packed_direct':lambda:PackedDirect(g,p),
            'packed_eager':lambda:EagerPacked(g,64,32,'sha',p),
            'journal400':lambda:JournalCache(g,64,98,'sha',p),
            'coalesced400':lambda:CoalescedCache(g,64,32,'sha',p),
            'compact400':lambda:CompactHistory(g,64,32,'sha',p),
        }
        times={v:[] for v in variants};counts={}
        for _ in range(5):
            order=list(variants);rng.shuffle(order)
            for v in order:
                t,s,_=run(variants[v],ops,want);times[v].append(t)
                if v in counts:assert s==counts[v]
                counts[v]=s
        for v,ts in times.items():
            _,s,mem=run(variants[v],ops,want,True)
            assert s==counts[v]
            rows.append(dict(distinct_sources=k,variant=v,median_ns=median(ts),samples_ns=ts,stats=s,memory=mem))
        print(k,{v:round(median(ts)/1e6,3) for v,ts in times.items()},flush=True)
    Path('compact_gap_result.json').write_text(json.dumps(rows,indent=2,sort_keys=True)+'\n')
    print('profiles',len(rows),'verified_queries',len(rows)*9*6)
if __name__=='__main__':main()
