"""Separate iteration: reuse prior full-run evidence; no mandatory prefix."""
from pathlib import Path
from hashlib import sha256
from time import perf_counter_ns
from statistics import median
from random import Random
from dataclasses import asdict
import json
from decision import ACTIONS,scope
from recurring import Registry,compile_rule,runtime_scope,graph_id
from decision_benchmark import fixed,novel_stream
from experiment import expected

def fixtures():
    return json.loads(Path(__file__).with_name('fixtures.json').read_text())

def learn(context):
    file=Path('decision_holdout.json')
    data=file.read_bytes();digest=sha256(data).hexdigest()
    rows=json.loads(data);rules=[]
    for f in fixtures():
        g,p=f['graph'],set(f['retained']);gid=graph_id(g,p)
        for rate in (16,6):
            label=f"{f['fixture']}:{f['policy']}:new{rate}"
            r=next(r for r in rows if r['workload']==label)
            if r['scope']!=scope():raise ValueError('stale training evidence')
            rules.append(compile_rule(label,context,gid,{a:r['median_ns'][a] for a in ACTIONS},digest+':'+label))
    reg=Registry(rules)
    Path('recurring_policy.json').write_text(reg.dumps()+'\n')
    return reg

def reveal(reg,context):
    results=[];rng=Random(3908)
    for f in fixtures():
        for rate,h,control in ((16,.8,'repeat'),(6,.45,'repeat'),(11,.6,'unknown')):
            g,p=f['graph'],set(f['retained'])
            label=f"{f['fixture']}:{f['policy']}:new{rate}"
            ops=novel_stream(g,p,rate,391208+rate,h)
            want=expected(g,p,ops);times={a:[] for a in (*ACTIONS,'adaptive')}
            choices=[];overhead=[];lookup=[];digest_times=[]
            for _ in range(5):
                order=list(times);rng.shuffle(order)
                for a in order:
                    if a!='adaptive':times[a].append(fixed(a,g,p,ops,want));continue
                    t=perf_counter_ns();gid=graph_id(g,p);dt=perf_counter_ns()-t
                    t=perf_counter_ns();choice=reg.choose(label,context,gid);lt=perf_counter_ns()-t
                    times[a].append(dt+lt+fixed(choice.action,g,p,ops,want))
                    choices.append(asdict(choice));overhead.append(dt+lt);lookup.append(lt);digest_times.append(dt)
            assert all(c==choices[0] for c in choices)
            med={a:int(median(ts)) for a,ts in times.items()}
            results.append(dict(workload=label,control=control,choice=choices[0],median_ns=med,
                 samples_ns=times,admission_ns=overhead,lookup_ns=lookup,graph_digest_ns=digest_times,
                 policy_digest=reg.digest,queries=sum(k=='query' for k,u,v in ops)))
            print(label,control,choice.status,choice.action,
                  {a:round(v/1e6,3) for a,v in med.items()},flush=True)
    Path('recurring_result.json').write_text(json.dumps(results,indent=2,sort_keys=True)+'\n')
    print('profiles',len(results),'queries',sum(r['queries']*4*5 for r in results))
if __name__=='__main__':
    context=runtime_scope()
    reg=learn(context)
    before=Path('recurring_policy.json').read_bytes()
    print('FROZEN',reg.digest,flush=True)
    reveal(Registry.loads(before),context)
    assert Path('recurring_policy.json').read_bytes()==before
