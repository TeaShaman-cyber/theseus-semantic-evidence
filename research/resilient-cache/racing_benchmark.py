"""Matched fresh-seed comparison with actual partial replays and charged wall time."""
from pathlib import Path
from statistics import median
from random import Random
from time import perf_counter_ns
from hashlib import sha256
import json
from decision import ACTIONS,canonical
from decision_benchmark import engine
from recurring import Registry,graph_id,runtime_scope
from feedback import Observation
from feedback_benchmark import fixtures,sessions,measured,trial
from racing import RacingLoop,run_probe

def race_trial(mode,g,p,ss,initial,seed):
    loop=RacingLoop(initial,period=6,budget=8,drift=mode=='racing_feedback')
    work=replay=meta=checked=0;rows=[];rng=Random(seed)
    for i,(phase,ops,want) in enumerate(ss):
        t=perf_counter_ns();action=loop.action;meta+=perf_counter_ns()-t
        cost,hits=measured(action,g,p,ops,want);work+=cost;checked+=256
        row=dict(session=i,phase=phase,action=action,cost_ns=cost,hits=hits,queries=256)
        t=perf_counter_ns();due=loop.observe(Observation(i,action,cost,256,hits))
        meta+=perf_counter_ns()-t
        if due:
            t=perf_counter_ns()
            alternatives=[a for a in ACTIONS if a!=action];rng.shuffle(alternatives)
            limit=85*cost//100;probes={}
            meta+=perf_counter_ns()-t
            for a in alternatives:
                t=perf_counter_ns()
                probe=run_probe(lambda:engine(a,g,p),ops,want,limit)
                replay+=perf_counter_ns()-t;checked+=probe.queries
                probes[a]=probe
            t=perf_counter_ns();loop.review_bounded(probes);meta+=perf_counter_ns()-t
            row['review']=loop.reviews[-1]
        row['next_action']=loop.action;rows.append(row)
    t=perf_counter_ns();receipt=canonical({'observations':loop.observations,'reviews':loop.reviews})
    meta+=perf_counter_ns()-t
    return dict(mode=mode,total_ns=work+replay+meta,work_ns=work,replay_ns=replay,
                meta_ns=meta,rows=rows,reviews=loop.reviews,receipt_bytes=len(receipt.encode()),queries=checked)

def main():
    g,p=fixtures();prior=Path('recurring_policy.json').read_bytes()
    initial=Registry.loads(prior).choose('rep-movs:full:new16',runtime_scope(),graph_id(g,p)).action
    assert initial=='journal'
    rng=Random(15940);results=[]
    for scenario in ('stable','shift'):
        for rep in range(3):
            seed=1592030+rep;ss=sessions(g,p,scenario,seed)
            modes=[*ACTIONS,'periodic','feedback','racing_periodic','racing_feedback'];rng.shuffle(modes)
            for mode in modes:
                fn=race_trial if mode.startswith('racing') else trial
                r=fn(mode,g,p,ss,initial,seed);r.update(scenario=scenario,rep=rep,seed=seed,
                     initial_rule_sha256=sha256(prior).hexdigest())
                results.append(r)
                print(scenario,rep,mode,round(r['total_ns']/1e6,2),'review',len(r['reviews']),
                      'switch',[(x['session'],x['action_after']) for x in r['reviews'] if x['version_after']!=x['version_before']],flush=True)
    Path('racing_result.json').write_text(json.dumps(results,indent=2,sort_keys=True)+'\n')
    print('trials',len(results),'queries',sum(r['queries'] for r in results))
    for scenario in ('stable','shift'):
        for mode in (*ACTIONS,'periodic','feedback','racing_periodic','racing_feedback'):
            rs=[r for r in results if r['scenario']==scenario and r['mode']==mode]
            print(scenario,mode,{k:round(median(r[k] for r in rs)/1e6,3) for k in ('total_ns','work_ns','replay_ns','meta_ns')})
if __name__=='__main__':main()
