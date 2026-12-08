"""Qualified actual HighFunction captures, identical finite-domain inputs."""
import os,sys,json,hashlib
from pathlib import Path
from collections import Counter
from statistics import median
from random import Random
from time import thread_time_ns,perf_counter_ns
from theseus_semantic_evidence.access import AddressSpaceSpec
from theseus_semantic_evidence.memory import ByteMemory
from theseus_semantic_evidence.memory_evaluator import MemoryBudget
from theseus_semantic_evidence.memory_partition import PartitionBudget,evaluate_partition
from cfg_workspace import evaluate_workspace_partition

def sha(b):return hashlib.sha256(b).hexdigest()

def main():
    q=Path(sys.argv[1]).resolve();d=q.parent;sys.path.insert(0,str(q))
    from qualification import qualify
    from qualification_test import fixture
    manifest=json.loads((q/'core-scalars-manifest.json').read_text())
    prior=json.loads((q/'core-scalars-control.json').read_text())
    priorrows={x['packet']:x for x in prior['rows']}
    addresses=tuple(0x100+4*i for i in range(8))
    values=(0,1,2,7,255,256,65535,0xffffffff)
    words={0x100+4*i:(0xf0000011+12345*i)&0xffffffff for i in range(16)}
    initial_bytes={('ram',a+j):byte for a,v in words.items() for j,byte in enumerate(v.to_bytes(4,'little'))}
    initial=ByteMemory('owned ordinary RAM assumptions','little',{'ram':AddressSpaceSpec(64,1)},initial_bytes)
    domains={'read':((0,addresses),),'value':((0,values),),'transfer':((0,addresses),(1,addresses)),
        'swap':((0,addresses),(1,addresses)),'choose':((0,addresses),(1,addresses),(2,(0,1,2,255))),
        'sum':((0,addresses),(1,(0,1,2,3))),'common':((0,addresses),(1,values))}
    modes={'immutable_off':(evaluate_partition,False),'workspace_off':(evaluate_workspace_partition,False),
           'immutable_prefix':(evaluate_partition,'prefix'),'workspace_prefix':(evaluate_workspace_partition,'prefix')}
    rng=Random(15969);out=[];checked=0;limitchecks=0
    os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    for name,rec in manifest['packets'].items():
        raw,record=qualify(*fixture(name));family=name.split('-O')[0]
        assert raw==(d/'projected'/name).read_bytes() and record=={k:rec[k] for k in ('identity','sha256')}
        assert sha((d/'src'/(family+'.c')).read_bytes())==rec['source_sha256']
        assert sha((d/'bin'/name.removesuffix('.packet.json')).read_bytes())==record['identity']['target_sha256']
        args=(raw,record,{},initial)
        kw=dict(spaces={433:'ram'},domains=domains[family],budget=PartitionBudget(cases=4096,operations=1000000,blocks=1000000),replay_budget=MemoryBudget(),prefix_nodes=16)
        ref=evaluate_partition(*args,**kw)
        assert not ref.unvisited and dict(Counter(c.status for c in ref.cases))==priorrows[name]['status']
        assert len(ref.cases)==priorrows[name]['cases']
        # Recheck completed reports and effect-only boundaries with independent C model.
        complete=effects=0
        for c in ref.cases:
            seeds=dict(c.scope.seeds);mem=dict(words);events=[]
            def read(a):
                events.append(('ram','READ',a,4));return mem[a]
            def write(a,v):
                events.append(('ram','WRITE',a,4));mem[a]=v
            if family=='read':ret=read(seeds[0])
            elif family=='value':ret=seeds[0]
            elif family=='transfer':ret=read(seeds[1]);write(seeds[0],ret)
            elif family=='swap':ret=read(seeds[0]);v=read(seeds[1]);write(seeds[0],v);write(seeds[1],ret)
            elif family=='choose':ret=read(seeds[0] if seeds[2] else seeds[1])
            elif family=='sum':ret=sum(read(seeds[0]+4*j) for j in range(seeds[1]))&0xffffffff
            else:
                for j in range(3):write(seeds[0]+4*j,j+1)
                ret=seeds[1]
            expected={('ram',a+j):byte for a,v in mem.items() for j,byte in enumerate(v.to_bytes(4,'little'))}
            if c.status=='RETURN':
                assert c.return_value==ret and dict(c.memory.known)==expected and c.events==tuple(events);complete+=1
            if family in ('swap','transfer') and c.return_reached:
                assert dict(c.memory.known)==expected and c.events==tuple(events);effects+=1
        for op_limit in (0,1,4,16):
            for cap in (0,1,16):
                k={**kw,'replay_budget':MemoryBudget(operations=op_limit),'prefix_nodes':cap,'cache_replays':'prefix'}
                a=evaluate_partition(*args,**k);b=evaluate_workspace_partition(*args,**k)
                assert a==b;limitchecks+=len(a.cases)
        rounds=[]
        for _ in range(5):
            order=list(modes);rng.shuffle(order)
            for seq in (order,order[::-1]):
                vals={}
                for mode in seq:
                    f,cache=modes[mode];start=perf_counter_ns();cpu=thread_time_ns()
                    r=f(*args,**kw,cache_replays=cache)
                    cpu=thread_time_ns()-cpu;wall=perf_counter_ns()-start
                    assert r==ref and dict(initial.known)==initial_bytes
                    checked+=len(r.cases)
                    vals[mode]=dict(cpu_ns=cpu,wall_ns=wall)
                rounds.append(dict(order=seq,results=vals))
        med={m:median(r['results'][m]['cpu_ns'] for r in rounds) for m in modes}
        print(name,len(ref.cases),{m:round(v/1e6,3) for m,v in med.items()},flush=True)
        out.append(dict(packet=name,cases=len(ref.cases),status=dict(Counter(c.status for c in ref.cases)),
                    source_complete=complete,source_effects=effects,median_cpu_ns=med,rounds=rounds))
    Path('cfg_workspace_result.json').write_text(json.dumps(dict(rows=out,timed_case_comparisons=checked,limited_case_comparisons=limitchecks,
        manifest_sha256=sha((q/'core-scalars-manifest.json').read_bytes())),indent=2,sort_keys=True)+'\n')
    print('total',{m:round(sum(r['median_cpu_ns'][m] for r in out)/1e6,3) for m in modes})
    print('checks',checked,limitchecks,'source complete/effects',sum(x['source_complete'] for x in out),sum(x['source_effects'] for x in out))
if __name__=='__main__':main()
