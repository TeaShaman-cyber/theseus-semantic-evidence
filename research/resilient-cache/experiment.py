"""Noncyclic streams, controlled graph edits, timing and separate memory run."""
from collections import deque
from pathlib import Path
from random import Random
from statistics import median
from time import perf_counter_ns
import json
import tracemalloc
from cache import ReachCache

def oracle(graph,p,s,d):
    q=deque([s]);seen={s}
    while q:
        for v in graph[q.popleft()]:
            if v not in d and v not in seen:
                seen.add(v);q.append(v)
    return frozenset(seen & p)

def stream(g,p,rate):
    rng=Random(15908);nodes=sorted(g);roots=sorted(p)
    g={u:set(vs) for u,vs in g.items()}
    hot=roots[:min(8,len(roots))]
    out=[]
    for i in range(512):
        if rate and i and i%rate==0:
            u=rng.choice(nodes);v=rng.choice(nodes)
            if v in g[u]:g[u].remove(v)
            else:g[u].add(v)
            out.append(('edit',u,frozenset(g[u])))
        s=rng.choice(hot if i%4!=0 else roots)
        d=frozenset() if i%4!=0 else frozenset(rng.sample([v for v in roots if v!=s],2))
        out.append(('query',s,d))
    return out

def expected(g,p,ops):
    g={u:set(vs) for u,vs in g.items()};out=[]
    for kind,u,v in ops:
        if kind=='edit':g[u]=v;out.append(None)
        else:out.append(oracle(g,p,u,v))
    return out

def run(g,p,ops,want,capacity,mode,integrity,measure=False):
    if measure:tracemalloc.start()
    c=ReachCache(g,capacity,mode,integrity,p)
    base=tracemalloc.get_traced_memory()[0] if measure else 0
    elapsed=0
    for (kind,u,v),answer in zip(ops,want):
        t=perf_counter_ns()
        if kind=='edit':c.replace(u,v);got=None
        else:got=c.query(u,v)
        elapsed+=perf_counter_ns()-t
        assert got==answer,(kind,u,v,got,answer)
    mem=None
    if measure:
        current,peak=tracemalloc.get_traced_memory();tracemalloc.stop()
        mem={'baseline_bytes':base,'retained_growth_bytes':current-base,'peak_growth_bytes':peak-base}
    return elapsed,dict(c.stats),mem

def main():
    rows=[]
    for fixture in json.loads(Path(__file__).with_name('fixtures.json').read_text()):
        name,policy=fixture['fixture'],fixture['policy']
        g,p=fixture['graph'],set(fixture['retained'])
        for rate in (0,32,4):
            ops=stream(g,p,rate);want=expected(g,p,ops)
            for cap,mode,integrity in [(0,'global',False),(8,'global',True),(8,'selective',True),(64,'global',False),(64,'global',True),(64,'selective',False),(64,'selective',True)]:
                times=[];stats=None
                for _ in range(3):
                    elapsed,stats,_=run(g,p,ops,want,cap,mode,integrity);times.append(elapsed)
                _,_,mem=run(g,p,ops,want,cap,mode,integrity,True)
                rows.append(dict(fixture=name,policy=policy,edit_every=rate,capacity=cap,mode=mode,integrity=integrity,queries=512,edits=len(ops)-512,distinct_keys=len({(u,v) for k,u,v in ops if k=='query'}),elapsed_ns=median(times),stats=stats,memory=mem))
            print(name,policy,rate,flush=True)
    Path('rerun.json').write_text(json.dumps(rows,indent=2,sort_keys=True)+'\n')
    print('profiles',len(rows),'verified_queries',sum(r['queries']*4 for r in rows))
if __name__=='__main__':main()
