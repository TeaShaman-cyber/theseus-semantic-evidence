"""Interleaved hot reuse and unique scans: fixed-capacity comparison."""
from collections import Counter
from itertools import combinations
from pathlib import Path
from random import Random
from statistics import median
import json,os
from paired_journal import timed,strategies
from reuse_audit import audit
from experiment import expected
from journal_benchmark import run

def panels():
    for seed in (1592059,1592060):
        rng=Random(seed)
        nodes=[f'n{i:03}' for i in range(256)]
        leaves=[f'x{i:03}' for i in range(128)]
        g={u:{nodes[i+1]} if i<255 else set() for i,u in enumerate(nodes)}
        g.update({u:set() for u in leaves})
        p=set(g)
        pairs=list(combinations(leaves,2));rng.shuffle(pairs)
        for scan,gap in [('none',0),('cheap',16),('cheap',96),('expensive',16),('expensive',96),('shift',96)]:
            ops=[];pos=0;edits=0
            for cycle in range(8):
                hot=nodes[8:16] if scan=='shift' and cycle>=4 else nodes[:8]
                # Two initial requests per key, then real alternating hot batches and scans.
                for u in hot:
                    for _ in range(2 if cycle==0 else 1):
                        ops.append(('query',u,frozenset()))
                for i in range(gap):
                    d=frozenset(pairs[pos]);pos+=1
                    u=nodes[0] if scan=='expensive' else leaves[0]
                    if u in d:u=leaves[1] if leaves[1] not in d else leaves[2]
                    ops.append(('query',u,d))
                    if i%16==15:
                        edits+=1
                        ops.append(('edit',leaves[-1],frozenset({leaves[-2]}) if edits%2 else frozenset()))
            yield f'{scan}:{gap}:{seed}',g,p,ops

def main():
    allowed=sorted(os.sched_getaffinity(0));os.sched_setaffinity(0,{allowed[0]})
    rng=Random(15961);out=[]
    for label,g,p,ops in panels():
        want=expected(g,p,ops)
        allv=strategies(g,p);vs={k:allv[k] for k in ('packed_direct','journal','hit_always','hit_repeat16','dormant_compact16')}
        rounds=[]
        for _ in range(3):
            order=list(vs);rng.shuffle(order)
            for seq in (order,order[::-1]):
                rounds.append(dict(order=seq,results={a:timed(vs[a],ops,want) for a in seq}))
        memory={}
        for a,f in vs.items():
            _,stats,mem=run(f,ops,want,True);memory[a]=dict(stats=stats,**mem)
        checked=audit(g,p,ops)
        # Unique scan deletion keys are disjoint from hot keys; verify workload property.
        scan_keys=[(u,d) for k,u,d in ops if k=='query' and d]
        assert len(scan_keys)==len(set(scan_keys))
        out.append(dict(label=label,queries=sum(k=='query' for k,u,d in ops),
                        rounds=rounds,memory=memory,**checked))
        print(label,{a:round(median(r['results'][a]['cpu_ns'] for r in rounds)/1e6,3) for a in vs},
              'lost',checked['counts']['lost_reuse'],'saved',checked['counts']['saved_reuse'],flush=True)
    Path('pollution_result.json').write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
    print('timed',len(out)*6*len(vs),'checks',sum(x['queries']*(7*len(vs)+2) for x in out))
    for group in ('none:0','cheap:16','cheap:96','expensive:16','expensive:96','shift:96'):
        xs=[x for x in out if x['label'].startswith(group+':')]
        print(group,{a:round(sum(median(r['results'][a]['cpu_ns'] for r in x['rounds']) for x in xs)/1e6,3) for a in vs},
            'hit always/repeat',sum(x['counts']['always_hits'] for x in xs),sum(x['counts']['repeat_hits'] for x in xs),
            'peak always/repeat',median(x['memory']['hit_always']['baseline_bytes']+x['memory']['hit_always']['peak_growth_bytes'] for x in xs),median(x['memory']['hit_repeat16']['baseline_bytes']+x['memory']['hit_repeat16']['peak_growth_bytes'] for x in xs))
if __name__=='__main__':main()
