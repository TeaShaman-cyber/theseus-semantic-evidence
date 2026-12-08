"""Profile original byte-slice report pipeline and two narrow transport ablations."""
import cProfile,pstats,json,gzip,sys,os
from pathlib import Path
from hashlib import sha256
from random import Random
from time import thread_time_ns,perf_counter_ns
from statistics import median
from collections import defaultdict,Counter

def sha(b):return sha256(b).hexdigest()
def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':')).encode()
def main():
    source=Path(sys.argv[1]).resolve();sys.path[:0]=[str(source),str(source/'suppression')]
    from criteria_capture import analyze_path
    from typed_criteria import analyze_path as typed
    from slice_control import cases
    from test_epoch_replay import ins
    from slice_replay import run
    from value_slice import analyze
    import theseus_semantic_evidence.memory as memory
    archive=json.loads(gzip.decompress(Path('capture_criteria.json.gz').read_bytes()))
    for name,digest in archive['source_hashes'].items():
        assert sha((source/name).read_bytes())==digest,name
    for name,digest in archive['raw_hashes'].items():
        assert sha((source/'raw'/name).read_bytes())==digest,name
    groups=defaultdict(list)
    for i,(name,regs,words) in enumerate(cases()):
        instr=ins(name)
        groups[name].append((i,instr,regs,words))
    refs={}
    # Compare complete original result; archived value/full graphs and criteria independently checked.
    rows={(r['case'],r['policy']):r for r in archive['rows']}
    for items in groups.values():
        for i,instr,regs,words in items:
            r=analyze_path(instr,regs,words);assert r['status']=='COMPLETE'
            refs[i]=sha(canonical(r))
            for policy in ('value','full'):
                row=rows[i,policy];assert row['instruction_sha256']==sha(canonical(instr))
                graph={u:sorted({v for label,vs in fields.items() if policy=='full' or label=='value' for v in vs})
                       for u,fields in r['graph'].items()}
                criteria=[[k,seeds,r['slices'][k][policy]] for k,seeds in r['criteria'].items()]
                assert {'graph':graph,'criteria':criteria}==archive['payloads'][row['payload']]
            for lim in (0,1,16):
                expected=analyze_path(instr,regs,words,lim)
                for repeat in (True,False):assert typed(instr,regs,words,lim,repeat_replay=repeat)==expected
    os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    p=cProfile.Profile();p.enable()
    for items in groups.values():
        for i,instr,regs,words in items:analyze_path(instr,regs,words)
    p.disable()
    stats=pstats.Stats(p)
    profile=[]
    for (path,line,func),(cc,nc,tt,ct,_) in sorted(stats.stats.items(),key=lambda x:-x[1][3]):
        profile.append(dict(file=Path(path).name,line=line,function=func,primitive_calls=cc,calls=nc,self_s=tt,cumulative_s=ct))
    modes={'reference':analyze_path,'typed_double':lambda i,r,w:typed(i,r,w,repeat_replay=True),'typed_single':typed}
    rng=Random(15966);results=[]
    for name,items in groups.items():
        rounds=[]
        for _ in range(3):
            order=list(modes);rng.shuffle(order)
            for seq in (order,order[::-1]):
                vals={}
                for mode in seq:
                    f=modes[mode];start=perf_counter_ns();cpu=thread_time_ns()
                    out=[f(instr,regs,words) for _,instr,regs,words in items]
                    cpu=thread_time_ns()-cpu;wall=perf_counter_ns()-start
                    assert all(sha(canonical(r))==refs[i] for r,(i,*_) in zip(out,items))
                    vals[mode]=dict(cpu_ns=cpu,wall_ns=wall)
                rounds.append(dict(order=seq,results=vals))
        med={m:median(r['results'][m]['cpu_ns'] for r in rounds) for m in modes}
        print(name,len(items),{m:round(v/1e6,3) for m,v in med.items()},flush=True)
        results.append(dict(group=name,cases=len(items),median_cpu_ns=med,rounds=rounds))
    out=dict(reference_sources=archive['source_hashes'],memory_sha256=sha(Path(memory.__file__).read_bytes()),
             profile_total_s=stats.total_tt,profile=profile,results=results,checks=dict(archived=2*len(refs),boundary=6*len(refs),
             timed=18*len(refs)),affinity=sorted(os.sched_getaffinity(0)))
    Path('pipeline_profile_result.json').write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
    print('total', {m:round(sum(r['median_cpu_ns'][m] for r in results)/1e6,3) for m in modes})
    print('profile',stats.total_tt,profile[:18])
    print('checks',out['checks'])
if __name__=='__main__':main()
