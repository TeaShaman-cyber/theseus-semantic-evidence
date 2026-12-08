"""Historical prefix equivalence + fresh capture; no artificial independence."""
from pathlib import Path
from statistics import median
from random import Random
from time import perf_counter_ns
from hashlib import sha256
import json
from decision import ACTIONS
from decision_benchmark import engine
from regime import Case,Memory,Sensor
from incremental import Incremental
from feedback_benchmark import fixtures,sessions

def capture(g,p,ops,want,action):
    t=perf_counter_ns();c=engine(action,g,p);elapsed=perf_counter_ns()-t
    sensor=Sensor();meta=0;queries=0
    for (kind,u,v),answer in zip(ops,want):
        t=perf_counter_ns()
        if kind=='edit':c.replace(u,v);got=None
        else:got=c.query(u,v);queries+=1
        elapsed+=perf_counter_ns()-t
        assert got==answer
        if sensor.queries<sensor.limit:
            t=perf_counter_ns();sensor.observe(kind,u,v);meta+=perf_counter_ns()-t
    return elapsed,sensor.key(),meta,queries

def main():
    data=Path('regime_consensus.json').read_bytes()
    old=Memory.loads(data);scope=old.scope
    rows=list(old.rows);rng=Random(15942)
    samples=[];checks=0
    for rep in range(9):
        rng.shuffle(rows)
        x=Incremental(scope);inc=batch=0
        for i,c in enumerate(rows):
            t=perf_counter_ns();x.add(c,scope);a=[x.rules(m) for m in ('strict','consensus')];inc+=perf_counter_ns()-t
            t=perf_counter_ns();b=[Memory.fit(rows[:i+1],scope,m).rules for m in ('strict','consensus')];batch+=perf_counter_ns()-t
            assert a==b
            checks+=2
        samples.append(dict(incremental_ns=inc,batch_ns=batch))
    assert x.rules('consensus')==old.rules
    archived=x.dumps();t=perf_counter_ns();reloaded=Incremental.loads(archived,scope);restore=perf_counter_ns()-t
    assert reloaded.dumps()==archived
    # Fresh observations preserve signatures at acquisition time.
    g,p=fixtures();fresh=[];queries=0
    for seed in (1592036,1592037):
        ss=sessions(g,p,'shift',seed)
        for i in (0,8,16):
            phase,ops,want=ss[i];costs={};keys=[];meta=0
            order=list(ACTIONS);rng.shuffle(order)
            for a in order:
                cost,key,over,n=capture(g,p,ops,want,a)
                costs[a]=cost;keys.append(key);meta+=over;queries+=n
            assert len(set(keys))==1
            case=Case('fresh:'+str(seed)+':'+str(i),str(seed),keys[0],costs,{})
            t=perf_counter_ns();reloaded.add(case,scope);update=perf_counter_ns()-t
            assert reloaded.rules('consensus')==Memory.fit([*old.rows,*[f['case'] for f in fresh],case],scope,'consensus').rules
            fresh.append(dict(case=case,phase=phase,capture_ns=meta,update_ns=update))
    from dataclasses import asdict
    result=dict(source_sha256=sha256(data).hexdigest(),historical_cases=len(rows),
        prefix_checks=checks,timings=samples,restore_ns=restore,archive_bytes=len(archived.encode()),
        fresh=[dict(f,case=asdict(f['case'])) for f in fresh],fresh_queries=queries,
        final_rules={m:[[list(k),v] for k,v in sorted(reloaded.rules(m).items())] for m in ('strict','consensus')})
    Path('incremental_result.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    Path('incremental_archive.json').write_text(reloaded.dumps()+'\n')
    assert Incremental.loads(Path('incremental_archive.json').read_text(),scope).dumps()==reloaded.dumps()
    print('checks',checks,'fresh queries',queries,'archive bytes',result['archive_bytes'])
    print('median ns',{k:median(s[k] for s in samples) for k in samples[0]})
    print('restore ns',restore,'fresh sensor/update',[(f['capture_ns'],f['update_ns']) for f in fresh])
    print('rules',result['final_rules'])
if __name__=='__main__':main()
