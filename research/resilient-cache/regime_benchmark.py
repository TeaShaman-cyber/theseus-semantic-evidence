"""Recall learned regimes from measured prefixes; compare lag and live switching."""
from pathlib import Path
from statistics import median
from random import Random
from time import perf_counter_ns
from hashlib import sha256
from dataclasses import asdict
import json
from decision import ACTIONS,canonical
from decision_benchmark import engine,execute
from recurring import runtime_scope,graph_id
from feedback_benchmark import fixtures,sessions,trial
from racing_benchmark import race_trial
from experiment import expected
from regime import Sensor,Case,Memory,vote

def context(g,p):
    return sha256(canonical([runtime_scope(),graph_id(g,p),
        sha256(Path('regime.py').read_bytes()).hexdigest()]).encode()).hexdigest()

def learn(g,p,ctx):
    rows=[];cache={}
    for fname in ('feedback_result.json','racing_result.json'):
        data=Path(fname).read_bytes();digest=sha256(data).hexdigest()
        for r in json.loads(data):
            k=(r['scenario'],r['seed'])
            if not r['reviews']:continue
            if k not in cache:cache[k]=sessions(g,p,*k)
            for v in r['reviews']:
                s=Sensor()
                for op in cache[k][v['session']][1]:s.observe(*op)
                c=Case(digest+':'+r['mode']+':'+str(k)+':'+str(v['session']),
                    str(r['seed']),s.key(),v['costs'],
                    {a:p['cost'] for a,p in v.get('probes',{}).items() if not p['complete']})
                rows.append(c)
    return {m:Memory.fit(rows,ctx,m) for m in ('strict','consensus')}

def fresh(g,p,scenario,seed):
    ss=sessions(g,p,'stable' if scenario=='stable' else 'shift',seed)
    if scenario=='unknown':
        rng=Random(seed+77);roots=sorted(p)
        for i in range(8,16):
            _,ops,_=ss[i];out=[]
            # Intermediate deletion fraction and repetition, not seen in history.
            for k,u,v in ops:
                if k=='query':
                    u=rng.choice(roots);v=frozenset(rng.sample([x for x in roots if x!=u],2)) if rng.random()<.5 else frozenset()
                out.append((k,u,v))
            ss[i]=('unknown',out,expected(g,p,out))
    return ss

def memory_trial(mode,g,p,ss,mem,ctx):
    work=meta=0;rows=[];prior=None
    for i,(phase,ops,want) in enumerate(ss):
        t=perf_counter_ns()
        sensor=Sensor();state='UNKNOWN';action='journal'
        if mode=='lag':state,action=mem.choose(prior,ctx)
        c=engine(action,g,p);setup=perf_counter_ns()-t
        work+=setup
        used=action;switched=False
        for j,((k,u,v),answer) in enumerate(zip(ops,want)):
            t=perf_counter_ns()
            if k=='edit':c.replace(u,v);got=None
            else:got=c.query(u,v)
            work+=perf_counter_ns()-t
            assert got==answer
            if sensor.queries<sensor.limit:
                t=perf_counter_ns();sensor.observe(k,u,v);meta+=perf_counter_ns()-t
                if sensor.queries==sensor.limit and mode=='prefix':
                    t=perf_counter_ns();state,new=mem.choose(sensor.key(),ctx);meta+=perf_counter_ns()-t
                    if new!=action:
                        t=perf_counter_ns()
                        # Reconstruct only from already executed edits; no future access.
                        current={u:set(v) for u,v in g.items()}
                        for k0,u0,v0 in ops[:j+1]:
                            if k0=='edit':current[u0]=v0
                        c=engine(new,current,p);work+=perf_counter_ns()-t
                        used=new;switched=True
        t=perf_counter_ns();prior=sensor.key()
        rows.append(dict(session=i,phase=phase,signature=prior,status=state,action=used,switched=switched))
        meta+=perf_counter_ns()-t
    t=perf_counter_ns();receipt=canonical(rows);meta+=perf_counter_ns()-t
    return dict(mode=mode,total_ns=work+meta,work_ns=work,meta_ns=meta,replay_ns=0,
                queries=256*len(ss),rows=rows,receipt_bytes=len(receipt.encode()))

def main():
    g,p=fixtures();ctx=context(g,p)
    t=perf_counter_ns();models=learn(g,p,ctx);fit_ns=perf_counter_ns()-t
    for name,m in models.items():
        Path('regime_'+name+'.json').write_text(m.dumps()+'\n')
        print(name,len(m.rows),m.rules,flush=True)
    data=Path('regime_consensus.json').read_bytes();mem=Memory.loads(data)
    assert mem.dumps()==models['consensus'].dumps()
    print('FROZEN',sha256(data).hexdigest(),'fit_ns',fit_ns,flush=True)
    rng=Random(15941);out=[]
    for scenario in ('stable','shift','unknown'):
        for rep in range(3):
            seed=1592033+rep;ss=fresh(g,p,scenario,seed)
            modes=[*ACTIONS,'racing_feedback','lag','prefix'];rng.shuffle(modes)
            for mode in modes:
                if mode in ('lag','prefix'):r=memory_trial(mode,g,p,ss,mem,ctx)
                elif mode=='racing_feedback':r=race_trial(mode,g,p,ss,'journal',seed)
                else:r=trial(mode,g,p,ss,'journal',seed)
                r.update(scenario=scenario,rep=rep,seed=seed)
                out.append(r)
                print(scenario,rep,mode,round(r['total_ns']/1e6,2),flush=True)
    assert Path('regime_consensus.json').read_bytes()==data
    Path('regime_result.json').write_text(json.dumps(dict(fit_ns=fit_ns,trials=out),indent=2,sort_keys=True)+'\n')
    print('trials',len(out),'queries',sum(r['queries'] for r in out))
    for scenario in ('stable','shift','unknown'):
        for mode in (*ACTIONS,'racing_feedback','lag','prefix'):
            rs=[r for r in out if r['scenario']==scenario and r['mode']==mode]
            print(scenario,mode,round(median(r['total_ns'] for r in rs)/1e6,3))
if __name__=='__main__':main()
