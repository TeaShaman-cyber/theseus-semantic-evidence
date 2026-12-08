"""Offline experience -> frozen trees -> independent measured execution."""
from pathlib import Path
from statistics import median
from random import Random
from time import perf_counter_ns
from hashlib import sha256
from dataclasses import asdict
import json
from cost_tree import Sample,fit,choose,decision_cost
from decision import ACTIONS,scope,canonical
from recurring import runtime_scope
from decision_benchmark import fixed,novel_stream
from coalesced_scale import panel
from experiment import expected

FEATURES=('vertices','edges_per_vertex_x1000','retained_per_vertex_x1000',
          'declared_queries','declared_edits_per_query_x1000','declared_hot_x1000',
          'declared_distinct_edit_sources_or_minus1')

def shape(g,p,q,ratio,hot,distinct):
    n=len(g)
    return (n,sum(map(len,g.values()))*1000//n,len(p)*1000//n,q,ratio,hot,distinct)

def inputs():
    return json.loads(Path('fixtures.json').read_text())

def describe(label,fixtures):
    name,pol,tail=label.split(':')
    if name.startswith('chain'):
        n=int(name[5:]);k=int(pol[3:]);gap=int(tail[3:])
        g,p,_=panel(n,k)
        return 'chain',shape(g,p,9,1000*gap,1000,k)
    f=fixtures[(name,pol)];g,p=f['graph'],set(f['retained'])
    rate=int(tail[3:]);hot={6:450,11:600,16:800}[rate]
    return name,shape(g,p,768,1000//rate,hot,-1)

def train():
    rows=[];receipts=[]
    fixtures={(f['fixture'],f['policy']):f for f in inputs()}
    for filename in ('decision_holdout.json','recurring_result.json'):
        data=Path(filename).read_bytes();digest=sha256(data).hexdigest()
        for r in json.loads(data):
            if filename=='decision_holdout.json' and r['scope']!=scope():raise ValueError('stale v1 evidence')
            group,x=describe(r['workload'],fixtures)
            ident=filename+':'+r['workload']
            costs=tuple(r['median_ns'][a] for a in ACTIONS)
            rows.append(Sample(ident,group,x,costs))
            receipts.append(dict(ident=ident,source_sha256=digest,group=group,x=x,costs=dict(zip(ACTIONS,costs))))
    return rows,receipts

def grouped(rows):
    out=[]
    for group in sorted({r.group for r in rows}):
        tr=[r for r in rows if r.group!=group]
        te=[r for r in rows if r.group==group]
        for loss in ('classification','cost'):
            t=fit(tr,loss)
            for r in te:
                s,a=choose(t,r.x)
                out.append(dict(group=group,ident=r.ident,loss=loss,status=s,action=a,
                   regret_ns=decision_cost(r,a,'cost'),cost_ns=r.costs[ACTIONS.index(a)],
                   direct_ns=r.costs[0],best_ns=min(r.costs)))
    return out

def fresh():
    for f in inputs():
        g,p=f['graph'],set(f['retained'])
        for rate,h in ((9,550),(20,850)):
            label=f"{f['fixture']}:{f['policy']}:new{rate}"
            yield label,g,p,shape(g,p,768,1000//rate,h,-1),novel_stream(g,p,rate,81226+rate,h/1000)
    for n in (768,3072,8192):
        for k,gap in ((1,96),(24,112)):
            g,p,_=panel(n,k);ops=[('query','n00000',frozenset())]
            for i in range(8*gap):
                u=f'x{i%k}'
                ops.append(('edit',u,frozenset({f'x{k}'}) if (i//k)%2==0 else frozenset()))
                if i%gap==gap-1:ops.append(('query','n00000',frozenset()))
            yield f'chain{n}:k{k}:gap{gap}',g,p,shape(g,p,9,gap*1000,1000,k),ops

def main():
    rows,evidence=train()
    trees={loss:fit(rows,loss) for loss in ('classification','cost')}
    artifact=dict(version='cost-tree-v1',authority=False,context=runtime_scope(),features=FEATURES,
                  depth=2,min_leaf=3,trees=trees,evidence=evidence)
    data=canonical(artifact)+'\n';Path('tree_policy.json').write_text(data)
    digest=sha256(data.encode()).hexdigest()
    cv=grouped(rows);Path('tree_grouped.json').write_text(json.dumps(cv,indent=2,sort_keys=True)+'\n')
    print('FROZEN',digest,'training',len(rows),flush=True)
    for k,t in trees.items():print(k,t['root'],flush=True)
    rng=Random(81226);out=[]
    for label,g,p,x,ops in fresh():
        want=expected(g,p,ops);times={a:[] for a in (*ACTIONS,*trees)}
        decisions={};overheads={k:[] for k in trees}
        for _ in range(5):
            order=list(times);rng.shuffle(order)
            for a in order:
                if a in ACTIONS:times[a].append(fixed(a,g,p,ops,want));continue
                t=perf_counter_ns()
                f=shape(g,p,*x[3:]);assert f==x
                s,act=choose(trees[a],f)
                overhead=perf_counter_ns()-t
                decisions[a]=(s,act);overheads[a].append(overhead)
                times[a].append(overhead+fixed(act,g,p,ops,want))
        costs={a:int(median(ts)) for a,ts in times.items()}
        out.append(dict(workload=label,x=x,decisions=decisions,median_ns=costs,samples_ns=times,
                        overheads_ns=overheads,queries=sum(k=='query' for k,u,v in ops),policy_sha256=digest))
        print(label,decisions,{a:round(v/1e6,3) for a,v in costs.items()},flush=True)
    assert Path('tree_policy.json').read_text()==data
    Path('tree_result.json').write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
    print('profiles',len(out),'oracle checked queries',sum(r['queries']*5*5 for r in out))
if __name__=='__main__':main()
