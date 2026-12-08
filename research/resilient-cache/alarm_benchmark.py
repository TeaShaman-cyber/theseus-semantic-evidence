"""Same prefix signature, distinct continuation; test reuse cap cost."""
from pathlib import Path
from statistics import median
from random import Random
from time import perf_counter_ns
from hashlib import sha256
import json
from decision import ACTIONS,canonical
from decision_benchmark import engine
from feedback_benchmark import fixtures,sessions,trial
from experiment import expected,oracle
from regime import Sensor,Memory
from regime_benchmark import context
from racing import run_probe
from exposure import Lease
from alarm import AlarmLease

def panel(g,p,scenario,seed):
    ss=[]
    for block in range(3):
        ss.extend(sessions(g,p,'shift',seed+100*block)[8:16])
    hot=max(sorted(p),key=lambda u:len(oracle(g,set(g),u,frozenset())))
    out=[]
    for i,(_,ops,want) in enumerate(ss):
        changed=scenario!='cold' and int(scenario[5:])<=i<int(scenario[5:])+8
        if changed:
            count=0;new=[]
            for kind,u,v in ops:
                if kind=='query':
                    count+=1
                    if count>32:u,v=hot,frozenset()
                new.append((kind,u,v))
            ops=new;want=expected(g,p,ops)
        s=Sensor()
        for op in ops:s.observe(*op)
        assert s.key()==(2,2,1)
        out.append(('alias' if changed else 'cold',ops,want))
    return out

def execute_observed(action,g,p,ops,want):
    t=perf_counter_ns();c=engine(action,g,p);elapsed=perf_counter_ns()-t
    sensor=Sensor();meta=0
    for (k,u,v),answer in zip(ops,want):
        t=perf_counter_ns()
        if k=='edit':c.replace(u,v);got=None
        else:got=c.query(u,v)
        elapsed+=perf_counter_ns()-t
        assert got==answer
        if sensor.queries<sensor.limit:
            t=perf_counter_ns();sensor.observe(k,u,v);meta+=perf_counter_ns()-t
    return elapsed,meta,sensor.key()

def recall(mode,g,p,ss,mem,ctx):
    baseline=int(median(c.exact['direct'] for c in mem.rows if c.key==(2,2,1) and 'direct' in c.exact))
    lease=None if mode=='unlimited' else AlarmLease(8,baseline) if mode=='alarm8' else Lease(int(mode[5:]))
    prior=None;work=meta=replay=0;checks=0;rows=[]
    for i,(phase,ops,want) in enumerate(ss):
        t=perf_counter_ns()
        status,a=mem.choose(prior,ctx);known=status=='CANDIDATE' and a=='direct'
        action=a if lease is None else lease.choose(known)
        meta+=perf_counter_ns()-t
        cost,over,key=execute_observed(action,g,p,ops,want);work+=cost;meta+=over;checks+=256
        row=dict(session=i,phase=phase,action=action,cost_ns=cost,signature=key)
        if lease is not None and lease.due:
            t=perf_counter_ns();compatible=key==prior
            if not compatible:lease.cancel()
            meta+=perf_counter_ns()-t
            if compatible:
                t=perf_counter_ns()
                probe=run_probe(lambda:engine('direct',g,p),ops,want,85*cost//100)
                replay+=perf_counter_ns()-t;checks+=probe.queries
                t=perf_counter_ns();lease.review(cost,probe);row['review']=lease.history[-1]
                meta+=perf_counter_ns()-t
        if mode=='alarm8':
            t=perf_counter_ns();row['alarm']=lease.observe_cost(action,cost);meta+=perf_counter_ns()-t
        prior=key;rows.append(row)
    t=perf_counter_ns();data=canonical(rows);meta+=perf_counter_ns()-t
    return dict(mode=mode,total_ns=work+meta+replay,work_ns=work,meta_ns=meta,replay_ns=replay,
                queries=checks,rows=rows,receipt_bytes=len(data.encode()))

def main():
    g,p=fixtures();ctx=context(g,p)
    data=Path('regime_consensus.json').read_bytes();mem=Memory.loads(data)
    assert mem.scope==ctx and mem.choose((2,2,1),ctx)==('CANDIDATE','direct')
    rng=Random(15944);out=[]
    for scenario in ('cold','alias4','alias12'):
        for rep in range(3):
            seed=1592043+rep;ss=panel(g,p,scenario,seed)
            modes=[*ACTIONS,'unlimited','lease8','alarm8'];rng.shuffle(modes)
            for mode in modes:
                r=trial(mode,g,p,ss,'journal',seed) if mode in ACTIONS else recall(mode,g,p,ss,mem,ctx)
                r.update(scenario=scenario,seed=seed,rep=rep)
                out.append(r)
                print(scenario,rep,mode,round(r['total_ns']/1e6,3),flush=True)
    Path('alarm_result.json').write_text(json.dumps(dict(source_sha256=sha256(data).hexdigest(),trials=out),indent=2,sort_keys=True)+'\n')
    print('trials',len(out),'queries',sum(r['queries'] for r in out))
    for scenario in ('cold','alias4','alias12'):
        for mode in (*ACTIONS,'unlimited','lease8','alarm8'):
            rs=[r for r in out if r['scenario']==scenario and r['mode']==mode]
            print(scenario,mode,{k:round(median(r[k] for r in rs)/1e6,3) for k in ('total_ns','work_ns','replay_ns','meta_ns')})
if __name__=='__main__':main()
