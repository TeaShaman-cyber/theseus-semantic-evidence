"""Measure forgone reuse and avoided pollution, separate from timing."""
from collections import Counter,deque
from hashlib import sha256
from pathlib import Path
from statistics import median,mean,stdev
from random import Random
import json,os,math
from paired_journal import cases,timed,strategies
from experiment import expected
from journal import JournalCache
from lazy_journal import LazyJournal

def walk(g,s,d):
    seen={s};q=deque([s]);edges=0
    while q:
        u=q.popleft()
        for v in g[u]:
            edges+=1
            if v not in d and v not in seen:seen.add(v);q.append(v)
    return seen,edges

def audit(g,p,ops):
    graph={u:set(v) for u,v in g.items()}
    models=[LazyJournal(g,64,98,'sha',p,hit_only=True),
            LazyJournal(g,64,98,'sha',p,ghost=16,hit_only=True)]
    counts=Counter();occ=Counter();rows=[]
    for i,(k,u,d) in enumerate(ops):
        if k=='edit':
            graph[u]=set(d)
            for c in models:c.replace(u,d)
            continue
        key=(u,d);occ[key]+=1;seen,edges=walk(graph,u,d)
        hits=[]
        for c in models:
            before=c.stats['hits'];got=c.query(u,d)
            assert got==frozenset(seen&p)
            hits.append(c.stats['hits']-before==1)
        a,b=hits
        label='both_hit' if a and b else 'both_miss' if not a and not b else 'lost_reuse' if a else 'saved_reuse'
        counts[label]+=1;counts[label+'_vertices']+=len(seen);counts[label+'_edges']+=edges
        if label in ('lost_reuse','saved_reuse'):
            counts[label+('_second' if occ[key]==2 else '_other')]+=1
            rows.append(dict(operation=i,kind=label,occurrence=occ[key],vertices=len(seen),edges=edges))
    for label,c in zip(('always','repeat'),models):
        counts[label+'_hits']=c.stats['hits']
        counts[label+'_bypassed']=c.stats['bypassed']
    return dict(counts=counts,discordant=rows)

def controlled():
    # Identical vertex count but different adjacency / reuse geometry.
    for seed in (1592056,1592057,1592058):
        rng=Random(seed)
        for family in ('chain','fan','layered'):
            n=256;nodes=[str(i) for i in range(n)]
            g={u:set() for u in nodes}
            for i,u in enumerate(nodes):
                if family=='chain' and i+1<n:g[u].add(nodes[i+1])
                elif family=='fan' and i<8:g[u].update(nodes[8:])
                elif family=='layered' and i+16<n:g[u].update(rng.sample(nodes[(i//16+1)*16:(i//16+2)*16],4))
            p=set(nodes);hot=nodes[:8];out=[]
            # Repeated scan pollution and bursts interleaved, with explicit edits.
            for phase in range(4):
                for i in range(96):
                    if i%16==0:
                        u=nodes[128+rng.randrange(64)]
                        v=nodes[192+rng.randrange(64)]
                        g0=set(g[u]);g0.symmetric_difference_update({v})
                        out.append(('edit',u,frozenset(g0)))
                    s=hot[i%8] if phase%2 else nodes[8+(i+phase*96)%248]
                    d=frozenset() if phase%2 else frozenset({nodes[(int(s)+13)%n]})
                    out.append(('query',s,d))
            yield f'{family}:{seed}',g,p,out

def bootstrap(rounds,base,new,seed):
    # Within fixed workload, resample entire forward/reverse pairs.
    blocks=[[(r['results'][base]['cpu_ns'],r['results'][new]['cpu_ns']) for r in rounds[i:i+2]] for i in range(0,len(rounds),2)]
    rng=Random(seed);draws=[]
    def ratio(bs):
        pairs=[p for b in bs for p in b]
        return median(b/a for a,b in pairs)
    for _ in range(2000):draws.append(ratio([rng.choice(blocks) for _ in blocks]))
    draws.sort()
    return dict(ratio=ratio(blocks),conditional_percentile=[draws[50],draws[1949]],blocks=len(blocks))

def main():
    old=Path('paired_journal_result.json').read_bytes();prior=json.loads(old)['workloads']
    # Audit previous workload pairs separately; no new timed claims.
    prior_rows=[]
    for label,g,p,ops in cases():
        a=audit(g,p,ops);prior_rows.append(dict(label=label,queries=sum(k=='query' for k,u,d in ops),**a))
    assert [x['label'] for x in prior_rows]==[x['label'] for x in prior]
    uncertainty=[]
    for i,x in enumerate(prior):
        for base,new in (('journal','hit_repeat16'),('lazy_repeat16','hit_repeat16')):
            ds=[(r['results'][new]['cpu_ns']-r['results'][base]['cpu_ns'])/1e6 for r in x['rounds']]
            uncertainty.append(dict(label=x['label'],base=base,new=new,mean_diff_ms=mean(ds),sd_diff_ms=stdev(ds),**bootstrap(x['rounds'],base,new,15957+i)))
    allowed=sorted(os.sched_getaffinity(0));os.sched_setaffinity(0,{allowed[0]})
    rng=Random(15958);fresh=[]
    for label,g,p,ops in controlled():
        want=expected(g,p,ops)
        allv=strategies(g,p);vs={k:allv[k] for k in ('packed_direct','journal','hit_always','hit_repeat16')}
        rounds=[]
        for _ in range(5):
            order=list(vs);rng.shuffle(order)
            for seq in (order,order[::-1]):
                rounds.append(dict(order=seq,results={a:timed(vs[a],ops,want) for a in seq}))
        a=audit(g,p,ops)
        fresh.append(dict(label=label,queries=sum(k=='query' for k,u,d in ops),rounds=rounds,**a))
        print(label,{v:round(median(r['results'][v]['cpu_ns'] for r in rounds)/1e6,3) for v in vs},a['counts'],flush=True)
    data=dict(prior_sha256=sha256(old).hexdigest(),prior_audit=prior_rows,uncertainty=uncertainty,fresh=fresh)
    Path('reuse_audit_result.json').write_text(json.dumps(data,indent=2,sort_keys=True)+'\n')
    for name,rows in [('prior',prior_rows),('fresh',fresh)]:
        c=Counter()
        for r in rows:c.update(r['counts'])
        print(name,dict(c))
    for x in ('journal','lazy_repeat16'):
        us=[u for u in uncertainty if u['base']==x]
        print('conditional intervals',x,'below1',sum(u['conditional_percentile'][1]<1 for u in us),'above1',sum(u['conditional_percentile'][0]>1 for u in us),'overlap',sum(u['conditional_percentile'][0]<=1<=u['conditional_percentile'][1] for u in us))
    print('fresh total', {v:round(sum(median(r['results'][v]['cpu_ns'] for r in x['rounds']) for x in fresh)/1e6,3) for v in vs})
if __name__=='__main__':main()
