"""Rolling structural support and observed result-size guard; actual switches."""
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
from regime import Memory
from regime_benchmark import context
from window import Window,decision

def calibration(g,p):
    # Fresh calibration seeds, disjoint from reveal. Only actual projected
    # result sizes on the known cold generator, not oracle choice/cost labels.
    sums=[]
    for seed in (1592046,1592047):
        for _,ops,want in sessions(g,p,'shift',seed)[8:16]:
            c=engine('direct',g,p);w=Window();q=0
            for (k,u,d),answer in zip(ops,want):
                if k=='edit':c.replace(u,d);w.edit();continue
                got=c.query(u,d);assert got==answer
                w.query(u,d,len(got));q+=1
                if q>=32 and q%8==0 and w.key()==(2,2,1):sums.append(w.result_sum)
    assert sums
    return dict(ceiling=max(sums),samples=len(sums),sums=sums,queries=4096)

def panel(g,p,scenario,seed):
    ss=sessions(g,p,'shift',seed)[8:16]
    ss+=sessions(g,p,'shift',seed+100)[8:16]
    hot=max(sorted(p),key=lambda u:len(oracle(g,set(g),u,frozenset())))
    rng=Random(seed+77);roots=sorted(p-{hot});out=[]
    for i,(_,ops,want) in enumerate(ss):
        changed=scenario!='cold' and 4<=i<12
        if changed:
            count=0;new=[]
            for kind,u,v in ops:
                if kind=='query':
                    count+=1
                    if count>32:
                        u=hot
                        v=frozenset() if scenario=='shape' else frozenset(rng.sample(roots,2))
                new.append((kind,u,v))
            ops=new;want=expected(g,p,ops)
        out.append((scenario if changed else 'cold',ops,want))
    return out

def adaptive(mode,g,p,ss,mem,ctx,ceiling):
    work=meta=0;rows=[];prior=None;prior_sum=0
    step=32 if mode=='block' else 8
    for i,(phase,ops,want) in enumerate(ss):
        t=perf_counter_ns()
        status,a=mem.choose(prior,ctx)
        limit=ceiling if mode=='output' else None
        action=decision(status,a,prior_sum,limit)
        w=Window();current=dict(g);q=0;switches=[];initial=action;direct_q=0
        c=engine(action,current,p);work+=perf_counter_ns()-t
        for (k,u,d),answer in zip(ops,want):
            t=perf_counter_ns()
            if k=='edit':c.replace(u,d);got=None
            else:got=c.query(u,d)
            work+=perf_counter_ns()-t
            assert got==answer
            t=perf_counter_ns()
            if k=='edit':current[u]=d;w.edit()
            else:
                q+=1;direct_q+=action=='direct'
                w.query(u,d,len(got))
            new=action
            if k=='query' and q>=32 and q%step==0:
                status,a=mem.choose(w.key(),ctx)
                new=decision(status,a,w.result_sum,limit)
            meta+=perf_counter_ns()-t
            if new!=action and q<256:
                t=perf_counter_ns();c=engine(new,current,p);work+=perf_counter_ns()-t
                action=new;switches.append((q,new))
        t=perf_counter_ns()
        prior=w.key();prior_sum=w.result_sum
        rows.append(dict(session=i,phase=phase,initial=initial,final=action,
                         signature=prior,result_sum=prior_sum,switches=switches,direct_queries=direct_q))
        meta+=perf_counter_ns()-t
    t=perf_counter_ns();receipt=canonical(rows);meta+=perf_counter_ns()-t
    return dict(mode=mode,total_ns=work+meta,work_ns=work,meta_ns=meta,replay_ns=0,
                queries=256*len(ss),rows=rows,receipt_bytes=len(receipt.encode()))

def main():
    g,p=fixtures();ctx=context(g,p);data=Path('regime_consensus.json').read_bytes()
    mem=Memory.loads(data);assert mem.scope==ctx
    t=perf_counter_ns();cal=calibration(g,p);cal['elapsed_ns']=perf_counter_ns()-t
    Path('window_calibration.json').write_text(json.dumps(cal,indent=2)+'\n')
    print('frozen calibration',cal['ceiling'],cal['samples'],cal['elapsed_ns'],flush=True)
    rng=Random(15948);out=[]
    for scenario in ('cold','shape','hidden'):
        for rep in range(3):
            seed=1592048+rep;ss=panel(g,p,scenario,seed)
            modes=[*ACTIONS,'block','rolling','output'];rng.shuffle(modes)
            for mode in modes:
                r=trial(mode,g,p,ss,'journal',seed) if mode in ACTIONS else adaptive(mode,g,p,ss,mem,ctx,cal['ceiling'])
                r.update(scenario=scenario,seed=seed,rep=rep)
                out.append(r)
                print(scenario,rep,mode,round(r['total_ns']/1e6,3),flush=True)
    Path('window_result.json').write_text(json.dumps(dict(source_sha256=sha256(data).hexdigest(),
        calibration_sha256=sha256(Path('window_calibration.json').read_bytes()).hexdigest(),trials=out),indent=2,sort_keys=True)+'\n')
    print('trials',len(out),'queries',sum(r['queries'] for r in out))
    for scenario in ('cold','shape','hidden'):
        for mode in (*ACTIONS,'block','rolling','output'):
            rs=[r for r in out if r['scenario']==scenario and r['mode']==mode]
            print(scenario,mode,{k:round(median(r[k] for r in rs)/1e6,3) for k in ('total_ns','work_ns','meta_ns')},
                'switches',sum(len(q.get('switches',())) for r in rs for q in r['rows']))
if __name__=='__main__':main()
