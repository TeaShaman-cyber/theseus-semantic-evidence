"""Equal history payload budgets; shared packed direct control."""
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
from experiment import expected,stream
from coalesced_scale import panel

def workloads():
    for f in json.loads(Path(__file__).with_name('fixtures.json').read_text()):
        g,p=f['graph'],set(f['retained'])
        for rate in (32,4):
            yield f"{f['fixture']}:{f['policy']}:mixed{rate}",g,p,stream(g,p,rate)
    for n in (256,1024,4096):
        for k in (1,8,64):
            yield f'chain{n}:local{k}',*panel(n,k)

def main():
    rows=[];rng=Random(159)
    for label,g,p,ops in workloads():
        want=expected(g,p,ops)
        variants={
            'set_direct':lambda:ReachCache(g,0,'global',False,p),
            'packed_direct':lambda:PackedDirect(g,p),
            'packed_eager':lambda:EagerPacked(g,64,32,'sha',p),
        }
        for budget in (112,400):
            j=(budget-8)//4;c=(budget-16)//12
            assert 8+4*j==16+12*c==budget
            variants[f'journal{budget}']=lambda l=j:JournalCache(g,64,l,'sha',p)
            variants[f'coalesced{budget}']=lambda l=c:CoalescedCache(g,64,l,'sha',p)
            variants[f'compact{budget}']=lambda l=c:CompactHistory(g,64,l,'sha',p)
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
            rows.append(dict(workload=label,variant=v,median_ns=median(ts),samples_ns=ts,
                stats=s,memory=mem,queries=sum(k=='query' for k,u,d in ops),edits=sum(k=='edit' for k,u,d in ops)))
        print(label,{v:round(median(ts)/1e6,3) for v,ts in times.items()},flush=True)
    Path('compact_result.json').write_text(json.dumps(rows,indent=2,sort_keys=True)+'\n')
    print('profiles',len(rows),'verified_queries',sum(r['queries']*6 for r in rows))
if __name__=='__main__':main()
