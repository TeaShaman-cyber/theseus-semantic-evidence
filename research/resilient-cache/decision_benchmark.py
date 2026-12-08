"""Frozen historical-prefix learner and prospective workload controls.
No counterfactual execution in the adaptive hot path.
"""
from pathlib import Path
from statistics import median
from random import Random
from time import perf_counter_ns
from hashlib import sha256
from dataclasses import asdict
import json
from cache import ReachCache
from journal import JournalCache
from compact import CompactHistory
from compact_benchmark import workloads
from experiment import expected
from coalesced_scale import panel
from decision import Experience,Policy,scope,features,canonical,ACTIONS

PREFIX=130
REPEATS=5

def engine(action,g,p):
    if action=='direct':return ReachCache(g,0,'global',False,p)
    if action=='journal':return JournalCache(g,64,98,'sha',p)
    if action=='compact':return CompactHistory(g,64,32,'sha',p)
    raise ValueError(action)

def execute(c,ops,want):
    t=0
    for (kind,u,v),answer in zip(ops,want):
        a=perf_counter_ns()
        if kind=='edit':c.replace(u,v);got=None
        else:got=c.query(u,v)
        t+=perf_counter_ns()-a
        assert got==answer,(kind,u,v)
    return t

def prefix(g,p,ops,want):
    t=perf_counter_ns()
    c=engine('direct',g,p)
    n=len(g);e=sum(map(len,g.values()))
    setup=perf_counter_ns()-t
    qs=[];es=[];spent=setup
    for (kind,u,v),answer in zip(ops[:PREFIX],want[:PREFIX]):
        t=perf_counter_ns()
        if kind=='edit':
            c.replace(u,v);es.append(u);got=None
        else:
            got=c.query(u,v);qs.append((u,v))
        spent+=perf_counter_ns()-t
        assert got==answer
    t=perf_counter_ns()
    f=features(n,e,qs,es)
    spent+=perf_counter_ns()-t
    return c,f,spent

def suffix(c,action,p,ops,want):
    t=perf_counter_ns()
    if action!='direct':
        # Reconstructing the selected engine from actual current adjacency
        # is deliberately charged; no hidden second graph or warm cache.
        c=engine(action,c._graph,p)
    setup=perf_counter_ns()-t
    return setup+execute(c,ops[PREFIX:],want[PREFIX:])

def fixed(action,g,p,ops,want):
    t=perf_counter_ns();c=engine(action,g,p);setup=perf_counter_ns()-t
    return setup+execute(c,ops,want)

def learn(context):
    rows=[];receipts=[];rng=Random(76)
    for label,g,p,ops in workloads():
        want=expected(g,p,ops);times={a:[] for a in ACTIONS}
        for _ in range(REPEATS):
            order=list(ACTIONS);rng.shuffle(order)
            for a in order:
                c,f,_=prefix(g,p,ops,want)
                times[a].append(suffix(c,a,p,ops,want))
        costs={a:int(median(ts)) for a,ts in times.items()}
        ident='historical-replay:'+label
        rows.append(Experience(ident,context,f,costs))
        receipts.append(dict(ident=ident,features=f,samples_ns=times,scope=context))
    policy=Policy.fit(rows)
    Path('decision_training.json').write_text(json.dumps(receipts,indent=2,sort_keys=True)+'\n')
    Path('decision_policy.json').write_text(policy.dumps()+'\n')
    return policy

def novel_stream(g,p,rate,seed,hot_fraction):
    rng=Random(seed);nodes=sorted(g);roots=sorted(p)
    g={u:set(v) for u,v in g.items()}
    hot=roots[-min(8,len(roots)):];ops=[]
    for i in range(768):
        if i and i%rate==0:
            u=rng.choice(nodes);v=rng.choice(nodes)
            g[u].symmetric_difference_update({v});ops.append(('edit',u,frozenset(g[u])))
        s=rng.choice(hot if rng.random()<hot_fraction else roots)
        d=frozenset() if rng.random()<hot_fraction else frozenset(rng.sample([v for v in roots if v!=s],2))
        ops.append(('query',s,d))
    return ops

def holdouts():
    for f in json.loads(Path(__file__).with_name('fixtures.json').read_text()):
        g,p=f['graph'],set(f['retained'])
        for rate,h in ((16,.8),(6,.45)):
            yield f"{f['fixture']}:{f['policy']}:new{rate}",g,p,novel_stream(g,p,rate,7612+rate,h)
    for n in (512,2048,6144):
        for k,gap in ((1,48),(16,128),(48,128)):
            g,p,_=panel(n,k);ops=[('query','n00000',frozenset())]
            for i in range(gap*8):
                u=f'x{i%k}'
                ops.append(('edit',u,frozenset({f'x{k}'}) if (i//k)%2==0 else frozenset()))
                if i%gap==gap-1:ops.append(('query','n00000',frozenset()))
            yield f'chain{n}:new{k}:gap{gap}',g,p,ops

def reveal(policy,context):
    results=[];rng=Random(7601)
    for label,g,p,ops in holdouts():
        want=expected(g,p,ops);times={a:[] for a in (*ACTIONS,'adaptive')}
        choices=[];overhead=[]
        for _ in range(REPEATS):
            order=list(times);rng.shuffle(order)
            for a in order:
                if a!='adaptive':times[a].append(fixed(a,g,p,ops,want));continue
                c,f,pre=prefix(g,p,ops,want)
                t=perf_counter_ns();choice=policy.choose(f,context);dt=perf_counter_ns()-t
                times[a].append(pre+dt+suffix(c,choice.action,p,ops,want))
                choices.append(asdict(choice));overhead.append(dt)
        assert all(c==choices[0] for c in choices)
        med={a:int(median(ts)) for a,ts in times.items()}
        results.append(dict(workload=label,features=f,scope=context,policy_digest=policy.digest,
            choice=choices[0],median_ns=med,samples_ns=times,selector_ns=overhead,
            queries=sum(k=='query' for k,u,v in ops),edits=sum(k=='edit' for k,u,v in ops),
            best_fixed=min(ACTIONS,key=lambda a:med[a])))
        print(label,choices[0]['status'],choices[0]['action'],results[-1]['best_fixed'],
              {a:round(v/1e6,3) for a,v in med.items()},flush=True)
    Path('decision_holdout.json').write_text(json.dumps(results,indent=2,sort_keys=True)+'\n')
    print('profiles',len(results),'queries',sum(r['queries']*4*REPEATS for r in results))
    return results

if __name__=='__main__':
    context=scope()
    policy=learn(context)
    print('FROZEN',policy.digest,'training cases',len(policy.rows),flush=True)
    before=Path('decision_policy.json').read_bytes()
    reloaded=Policy.loads(before)
    assert reloaded.digest==policy.digest
    results=reveal(reloaded,context)
    assert Path('decision_policy.json').read_bytes()==before
    print('policy unchanged after holdout')
