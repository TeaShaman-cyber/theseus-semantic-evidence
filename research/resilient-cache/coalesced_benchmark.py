"""Measure locality of writes, including expensive dormant queries."""
from pathlib import Path
from statistics import median
from random import Random
import json
from cache import ReachCache
from journal import JournalCache
from ablation import EagerPacked, RevisionPacked
from coalesced import CoalescedCache
from journal_benchmark import run
from experiment import stream,expected,oracle

def locality(g,p,k):
    g={u:set(v) for u,v in g.items()}
    roots=sorted(p)
    root=max(roots,key=lambda u:len(oracle(g,set(g),u,frozenset())))
    # Disjoint edit component, so the expensive query never changes.
    for i in range(129):g[f'isolated:{i}']=set()
    rng=Random(159)
    ops=[('query',root,frozenset())]
    for i in range(512):
        u=f'isolated:{i%k}'
        v=f'isolated:{128}'
        g[u].symmetric_difference_update({v})
        ops.append(('edit',u,frozenset(g[u])))
        if i%64==63:ops.append(('query',root,frozenset()))
    # Replay from original isolated rows, not their final values.
    for i in range(129):g[f'isolated:{i}']=set()
    return g,p,ops

def main():
    rows=[];rng=Random(159)
    for f in json.loads(Path(__file__).with_name('fixtures.json').read_text()):
        g,p=f['graph'],set(f['retained'])
        for label in ('mixed32','mixed4','local1','local8','local32','local64'):
            if label.startswith('local'):gg,pp,ops=locality(g,p,int(label[5:]))
            else:gg,pp,ops=g,p,stream(g,p,int(label[5:]))
            want=expected(gg,pp,ops)
            variants={
                'direct':lambda:ReachCache(gg,0,'global',False,pp),
                'eager':lambda:EagerPacked(gg,64,32,'sha',pp),
                'journal32':lambda:JournalCache(gg,64,32,'sha',pp),
                'revision':lambda:RevisionPacked(gg,64,32,'sha',pp),
                'coalesced8':lambda:CoalescedCache(gg,64,8,'sha',pp),
                'coalesced32':lambda:CoalescedCache(gg,64,32,'sha',pp),
            }
            times={k:[] for k in variants};counts={}
            for _ in range(5):
                order=list(variants);rng.shuffle(order)
                for k in order:
                    t,s,_=run(variants[k],ops,want);times[k].append(t)
                    if k in counts:assert s==counts[k]
                    counts[k]=s
            for k,ts in times.items():
                _,stats,mem=run(variants[k],ops,want,True)
                assert stats==counts[k]
                rows.append(dict(fixture=f['fixture'],policy=f['policy'],workload=label,
                    variant=k,queries=sum(op[0]=='query' for op in ops),
                    edits=sum(op[0]=='edit' for op in ops),median_ns=median(ts),
                    samples_ns=ts,stats=stats,memory=mem))
            print(f['fixture'],f['policy'],label,flush=True)
    Path('coalesced_result.json').write_text(json.dumps(rows,indent=2,sort_keys=True)+'\n')
    print('profiles',len(rows),'verified_queries',sum(r['queries']*6 for r in rows))
if __name__=='__main__':main()
