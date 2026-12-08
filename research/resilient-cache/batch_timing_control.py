"""Measure same propagation without per-edge audit increments."""
import json,sys,os
from pathlib import Path
from statistics import median
from random import Random
from time import thread_time_ns,perf_counter_ns
from batch_benchmark import cases,direct
from batch_noaudit import delta,condense
from batch_criteria import delta as audited_delta,condense as audited_condense
from itertools import product
from practical_criteria import oracle

def main():
    vs=range(3);edges=list(product(vs,repeat=2))
    roots=[(str(i),[u for u in vs if i>>u&1]) for i in range(8)]
    for mask in range(1<<len(edges)):
        g={u:set() for u in vs}
        for i,(u,v) in enumerate(edges):
            if mask>>i&1:g[u].add(v)
        w=[oracle(g,ss) for _,ss in roots]
        assert delta(g,roots)[0]==condense(g,roots)[0]==w
    os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    rng=Random(15965);out=[]
    modes=dict(direct=direct,delta=delta,condense=condense,audited_delta=audited_delta,audited_condense=audited_condense)
    for name,items in cases(*sys.argv[1:]):
        rounds=[]
        for _ in range(3):
            order=list(modes);rng.shuffle(order)
            for seq in (order,order[::-1]):
                results={}
                for mode in seq:
                    f=modes[mode];start=perf_counter_ns();cpu=thread_time_ns()
                    res=[f(g,roots)[0] for g,roots,_ in items]
                    cpu=thread_time_ns()-cpu;wall=perf_counter_ns()-start
                    assert all(a==b for a,(_,_,b) in zip(res,items))
                    results[mode]=dict(cpu_ns=cpu,wall_ns=wall)
                rounds.append(dict(order=seq,results=results))
        med={m:median(r['results'][m]['cpu_ns'] for r in rounds) for m in modes}
        out.append(dict(group=name,criteria=sum(len(r) for _,r,_ in items),rounds=rounds,median_cpu_ns=med))
        print(name,{m:round(v/1e6,3) for m,v in med.items()},flush=True)
    Path('batch_timing_control_result.json').write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
    print('checks',sum(r['criteria']*6*len(modes) for r in out))
    print('byte totals',{m:round(sum(r['median_cpu_ns'][m] for r in out[:16])/1e6,3) for m in modes})
if __name__=='__main__':main()
