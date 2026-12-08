"""Actual prior report pipeline, local memory workspace vs immutable snapshots."""
import sys,os,gzip,json,cProfile,pstats,tracemalloc
from pathlib import Path
from hashlib import sha256
from random import Random
from collections import defaultdict
from statistics import median
from time import thread_time_ns,perf_counter_ns
from copy import deepcopy

def sha(b):return sha256(b).hexdigest()
def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':')).encode()
def main():
    source=Path(sys.argv[1]).resolve();sys.path[:0]=[str(source),str(source/'suppression')]
    from criteria_capture import analyze_path as ref
    from slice_replay import run as replay
    from workspace_replay import run as candidate_replay
    from workspace_pipeline import analyze_path as candidate
    from typed_criteria import analyze_path as previous
    from slice_control import cases
    from test_epoch_replay import ins,WORDS
    from theseus_semantic_evidence import memory
    archive=json.loads(gzip.decompress(Path('capture_criteria.json.gz').read_bytes()))
    for f,h in archive['source_hashes'].items():assert sha((source/f).read_bytes())==h
    for f,h in archive['raw_hashes'].items():assert sha((source/'raw'/f).read_bytes())==h
    groups=defaultdict(list);refs={};checks=0
    for i,(name,regs,words) in enumerate(cases()):
        instr=ins(name);groups[name].append((i,instr,regs,words))
        for lim in (0,1,16):
            expected=replay(instr,regs,words,lim)
            r=ref(instr,regs,words,lim)
            for work in (False,True):
                assert candidate_replay(instr,regs,words,lim,workspace=work)==expected
                assert candidate(instr,regs,words,lim,workspace=work)==r
                checks+=2
            if lim==16:
                assert r['status']=='COMPLETE'
                assert previous(instr,regs,words)==r
                refs[i]=sha(canonical(r));checks+=1
    bad=deepcopy(ins('add-src'));bad['bytes']='00'
    for i,r,w,status in [(bad,{0:3,0x38:0x100},WORDS,'UNQUALIFIED_CAPTURE'),
            (ins('rep-movs'),{0x38:0x110,0x30:0x10c,8:2,0x20a:2},WORDS,'UNKNOWN_DF'),
            (ins('add-src'),{0:3,0x38:0x100},{},'UNKNOWN_READ')]:
        a=ref(i,r,w);assert a['status']==status
        for work in (False,True):
            assert candidate(i,r,w,workspace=work)==a
            assert candidate_replay(i,r,w,workspace=work)==replay(i,r,w)
            checks+=2
    print('boundary comparisons',checks,flush=True)
    os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    rng=Random(15968);rows=[];modes={'reference':ref,'typed_immutable':candidate,'typed_workspace':lambda i,r,w:candidate(i,r,w,workspace=True)}
    for name,items in groups.items():
        rounds=[]
        for _ in range(2):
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
        peaks={}
        for mode,f in modes.items():
            pp=[]
            for i,instr,regs,words in items:
                tracemalloc.start();r=f(instr,regs,words);peak=tracemalloc.get_traced_memory()[1];tracemalloc.stop()
                assert sha(canonical(r))==refs[i];pp.append(peak)
            peaks[mode]=dict(median=median(pp),maximum=max(pp))
        med={m:median(r['results'][m]['cpu_ns'] for r in rounds) for m in modes}
        print(name,len(items),{m:round(v/1e6,3) for m,v in med.items()},'peak',peaks,flush=True)
        rows.append(dict(group=name,cases=len(items),median_cpu_ns=med,rounds=rounds,peaks=peaks))
    p=cProfile.Profile();p.enable()
    for items in groups.values():
        for _,i,r,w in items:candidate(i,r,w,workspace=True)
    p.disable();stats=pstats.Stats(p)
    profile=[dict(file=Path(k[0]).name,line=k[1],function=k[2],calls=v[1],self_s=v[2],cumulative_s=v[3]) for k,v in sorted(stats.stats.items(),key=lambda x:-x[1][3])]
    out=dict(source_hashes=archive['source_hashes'],memory_sha256=sha(Path(memory.__file__).read_bytes()),results=rows,profile_total_s=stats.total_tt,profile=profile,checks=dict(boundary=checks,timed=12*len(refs),memory=3*len(refs)))
    Path('workspace_result.json').write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
    print('total',{m:round(sum(r['median_cpu_ns'][m] for r in rows)/1e6,3) for m in modes})
    print('profile',stats.total_tt,profile[:12]);print('checks',out['checks'])
if __name__=='__main__':main()
