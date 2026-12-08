"""Actual feedback execution; replay only completed sessions, no oracle scheduling."""
from pathlib import Path
from statistics import median
from random import Random
from time import perf_counter_ns
from hashlib import sha256
import json
from decision import ACTIONS,canonical
from decision_benchmark import engine,execute
from recurring import Registry,graph_id,runtime_scope
from experiment import expected,oracle
from feedback import Loop,Observation

def fixtures():
    f=next(f for f in json.loads(Path('fixtures.json').read_text()) if f['fixture']=='rep-movs' and f['policy']=='full')
    return f['graph'],set(f['retained'])

def sessions(g,p,scenario,seed):
    # Same captured initial graph per session. Warm repeated expensive query;
    # cold diverse queries to cheaper roots. Controlled workload drift, not
    # a claim about production occurrence frequencies.
    rng=Random(seed);roots=sorted(p);nodes=sorted(g)
    sizes={u:len(oracle(g,set(g),u,frozenset())) for u in roots}
    hot=max(roots,key=lambda u:(sizes[u],u))
    cheap=sorted(roots,key=lambda u:(sizes[u],u))[:max(8,len(roots)//3)]
    result=[]
    for i in range(24):
        phase='cold' if scenario=='shift' and 8<=i<16 else 'warm'
        work={u:set(vs) for u,vs in g.items()};ops=[]
        for j in range(256):
            if j and j%(16 if phase=='warm' else 4)==0:
                u=rng.choice(nodes);v=rng.choice(nodes)
                work[u].symmetric_difference_update({v})
                ops.append(('edit',u,frozenset(work[u])))
            if phase=='warm':
                s=hot if rng.random()<.95 else rng.choice(roots);d=frozenset()
            else:
                s=rng.choice(cheap);d=frozenset(rng.sample([u for u in roots if u!=s],2))
            ops.append(('query',s,d))
        result.append((phase,ops,expected(g,p,ops)))
    return result

def measured(action,g,p,ops,want):
    t=perf_counter_ns();c=engine(action,g,p);setup=perf_counter_ns()-t
    elapsed=setup+execute(c,ops,want)
    t=perf_counter_ns();hits=c.stats.get('hits',0);summary=perf_counter_ns()-t
    return elapsed+summary,hits

def trial(mode,g,p,ss,initial,seed):
    loop=None if mode in ACTIONS else Loop(initial,period=6,budget=8,drift=mode=='feedback')
    total=work=replay=meta=0;rows=[];rng=Random(seed)
    for i,(phase,ops,want) in enumerate(ss):
        t=perf_counter_ns();action=mode if loop is None else loop.action
        meta+=perf_counter_ns()-t
        cost,hits=measured(action,g,p,ops,want);work+=cost
        row=dict(session=i,phase=phase,action=action,cost_ns=cost,hits=hits,queries=256)
        if loop is not None:
            t=perf_counter_ns();due=loop.observe(Observation(i,action,cost,256,hits))
            meta+=perf_counter_ns()-t
            if due:
                alternatives=[a for a in ACTIONS if a!=action];rng.shuffle(alternatives)
                costs={action:cost}
                for a in alternatives:
                    elapsed,_=measured(a,g,p,ops,want)
                    costs[a]=elapsed;replay+=elapsed
                t=perf_counter_ns();loop.review(costs);meta+=perf_counter_ns()-t
                row['review']=loop.reviews[-1]
            row['next_action']=loop.action
        rows.append(row)
    if loop is not None:
        t=perf_counter_ns();receipt=canonical({'observations':loop.observations,'reviews':loop.reviews})
        meta+=perf_counter_ns()-t
        reviews=loop.reviews
        receipt_bytes=len(receipt.encode())
    else:reviews=[];receipt_bytes=0
    return dict(mode=mode,total_ns=work+replay+meta,work_ns=work,replay_ns=replay,
                meta_ns=meta,rows=rows,reviews=reviews,receipt_bytes=receipt_bytes,
                queries=256*(len(ss)+2*len(reviews)))

def main():
    g,p=fixtures()
    prior=Path('recurring_policy.json').read_bytes()
    reg=Registry.loads(prior)
    initial=reg.choose('rep-movs:full:new16',runtime_scope(),graph_id(g,p)).action
    assert initial=='journal'
    rng=Random(15939);results=[]
    for scenario in ('stable','shift'):
        for rep in range(3):
            seed=1592027+rep;ss=sessions(g,p,scenario,seed)
            modes=[*ACTIONS,'periodic','feedback'];rng.shuffle(modes)
            for mode in modes:
                r=trial(mode,g,p,ss,initial,seed);r.update(scenario=scenario,rep=rep,seed=seed,
                     initial_rule_sha256=sha256(prior).hexdigest())
                results.append(r)
                print(scenario,rep,mode,round(r['total_ns']/1e6,2),
                      'review',len(r['reviews']),'switch',[(x['session'],x['action_after']) for x in r['reviews'] if x['version_after']!=x['version_before']],flush=True)
    Path('feedback_result.json').write_text(json.dumps(results,indent=2,sort_keys=True)+'\n')
    print('trials',len(results),'queries',sum(r['queries'] for r in results))
    for scenario in ('stable','shift'):
        for mode in (*ACTIONS,'periodic','feedback'):
            rs=[r for r in results if r['scenario']==scenario and r['mode']==mode]
            print(scenario,mode,{k:round(median(r[k] for r in rs)/1e6,3) for k in ('total_ns','work_ns','replay_ns','meta_ns')})
if __name__=='__main__':main()
