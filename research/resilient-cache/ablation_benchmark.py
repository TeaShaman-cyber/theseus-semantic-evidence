"""Interleaved same-format comparison with a separate cold-entry stress stream."""
from pathlib import Path
from statistics import median
from random import Random
import json
from cache import ReachCache
from journal import JournalCache
from ablation import EagerPacked, RevisionPacked
from journal_benchmark import run
from experiment import stream,expected

def dormant(g,p):
    # Disjoint graph: a dormant cache entry survives changes in another component.
    # This synthetic control is deliberately favorable to last-change tracking.
    g={u:set(v) for u,v in g.items()}
    for i in range(64):
        g[f'isolated:{i}']=set()
    p=set(p)|{'isolated:0'}
    root=sorted(p-{'isolated:0'})[0]
    ops=[('query',root,frozenset())]
    for i in range(256):
        ops.append(('edit','isolated:0',frozenset({f'isolated:{1+i%63}'})))
        if i%64==63:ops.append(('query',root,frozenset()))
    return g,p,ops

def main():
    rows=[];rng=Random(159)
    for f in json.loads(Path(__file__).with_name('fixtures.json').read_text()):
        g,p=f['graph'],set(f['retained'])
        for rate in (0,32,4,'dormant'):
            if rate=='dormant':gg,pp,ops=dormant(g,p)
            else:gg,pp,ops=g,p,stream(g,p,rate)
            want=expected(gg,pp,ops)
            variants={
                'json_eager':lambda:ReachCache(gg,64,'selective',True,pp),
                'packed_eager':lambda:EagerPacked(gg,64,32,'sha',pp),
                'packed_journal8':lambda:JournalCache(gg,64,8,'sha',pp),
                'packed_journal32':lambda:JournalCache(gg,64,32,'sha',pp),
                'packed_revision':lambda:RevisionPacked(gg,64,32,'sha',pp),
                'direct':lambda:ReachCache(gg,0,'global',False,pp),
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
                rows.append(dict(fixture=f['fixture'],policy=f['policy'],rate=rate,variant=k,
                    queries=sum(op[0]=='query' for op in ops),edits=sum(op[0]=='edit' for op in ops),
                    median_ns=median(ts),samples_ns=ts,stats=stats,memory=mem))
            print(f['fixture'],f['policy'],rate,flush=True)
    Path('ablation_result.json').write_text(json.dumps(rows,indent=2,sort_keys=True)+'\n')
    print('profiles',len(rows),'verified_queries',sum(r['queries']*6 for r in rows))
if __name__=='__main__':main()
