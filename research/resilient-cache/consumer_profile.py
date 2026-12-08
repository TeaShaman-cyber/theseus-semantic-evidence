"""Profile existing artifact intake/audit, not target acquisition or execution."""
import json,os,sys,resource,hashlib
from pathlib import Path
from collections import Counter
from statistics import median
from time import perf_counter_ns,process_time_ns
from random import Random
from firmware_corpus_audit import warehouse,E490_TARGET
from warehouse_batch import audit
from practical_criteria import rea_case
from practical_overlap import summary
from theseus_semantic_evidence.cfg import verify_capture
import duckdb

def sha(raw):return hashlib.sha256(raw).hexdigest()

def timed(fn):
    before=resource.getrusage(resource.RUSAGE_CHILDREN)
    start=perf_counter_ns();cpu=process_time_ns()
    result=fn()
    cpu=process_time_ns()-cpu;wall=perf_counter_ns()-start
    after=resource.getrusage(resource.RUSAGE_CHILDREN)
    child=round(1e9*(after.ru_utime+after.ru_stime-before.ru_utime-before.ru_stime))
    return result,dict(wall_ns=wall,total_cpu_ns=cpu+child)

def packet_pass(root):
    phases=Counter();inventory=Counter();overlap=Counter();codes=Counter()
    for f in sorted(root.glob('*.packet.json')):
        t=perf_counter_ns();raw=f.read_bytes();x=json.loads(raw)
        phases['read_and_identity_parse']+=perf_counter_ns()-t
        t=perf_counter_ns()
        assert x['target_sha256']==E490_TARGET and x['language']=='NDS32:LE:32:default'
        identity={k:x[k] for k in ('capture','target_sha256','language','compiler','procedure')}
        p=verify_capture(raw,{'sha256':sha(raw),'identity':identity})
        phases['digest_and_structure_validation']+=perf_counter_ns()-t
        t=perf_counter_ns()
        ops=[op for b in p['blocks'] for op in b['ops']]
        g={op['id']:set() for op in ops}
        unresolved=[]
        for op in ops:
            for i,v in enumerate(op['inputs']):
                if 'def' in v:g[op['id']].add(v['def'])
                elif v['space']=='unique' and 'param' not in v:
                    marker='unresolved:'+op['id']+':'+str(i)
                    g[marker]=set();g[op['id']].add(marker);unresolved.append(marker)
        roots=[(op['code'],[op['id']]) for op in ops
               if op['code'] in ('RETURN','CBRANCH','LOAD','STORE','CALL','CALLIND','BRANCHIND','CALLOTHER')]
        phases['graph_projection']+=perf_counter_ns()-t
        t=perf_counter_ns()
        from practical_criteria import oracle
        want=[oracle(g,ss) for _,ss in roots]
        total=sum(map(len,want));union=len(set().union(*want))
        overlap.update(visited_sum=total,union=union,revisited=total-union,criteria=len(want))
        inventory.update(packets=1,blocks=len(p['blocks']),operations=len(ops),
            unresolved_unique_markers=len(unresolved),criteria_reaching_marker=sum(any(u.startswith('unresolved:') for u in w) for w in want))
        codes.update(k for k,_ in roots)
        phases['closure_and_summary']+=perf_counter_ns()-t
    return dict(inventory=dict(inventory),criteria_by_opcode=dict(codes),overlap=dict(overlap)),dict(phases)

def rea_pass(path):
    t=perf_counter_ns();_,g,roots,meta=rea_case(path);a=perf_counter_ns()-t
    t=perf_counter_ns();s=summary(g,roots);b=perf_counter_ns()-t
    return s,dict(read_parse_validate_project=a,closure_and_summary=b)

def main():
    root,packets,rea=map(Path,sys.argv[1:])
    os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    dbs=[root/p for p in ('r17/firmware.duckdb','r17-graph/graph.duckdb','r17-transfer/transfer.duckdb')]
    before=[sha(p.read_bytes()) for p in dbs]
    old=json.loads(Path('firmware_corpus_audit_result.json').read_text())
    refs=old['l14'];packet_ref={k:v for k,v in old['e490'].items() if k!='measured'}
    rea_ref=json.loads(Path('practical_overlap_result.json').read_text())['rea-observed-def-use']
    assert warehouse(root)==audit(root)==refs
    assert packet_pass(packets)[0]==packet_ref
    assert rea_pass(rea)[0]==rea_ref
    rng=Random(15970);samples=[]
    for _ in range(5):
        order=['cli','batch'];rng.shuffle(order)
        for seq in (order,order[::-1]):
            results={}
            for mode in seq:
                result,tm=timed(lambda:(warehouse if mode=='cli' else audit)(root))
                assert result==refs;results[mode]=tm
            samples.append(dict(order=seq,results=results))
    stages={}
    for name,fn,ref in [('e490',lambda:packet_pass(packets),packet_ref),('rea',lambda:rea_pass(rea),rea_ref)]:
        rr=[]
        for _ in range(15):
            (result,parts),tm=timed(fn);assert result==ref
            rr.append(dict(parts_ns=parts,**tm))
        stages[name]=rr
    assert before==[sha(p.read_bytes()) for p in dbs]
    result=dict(engine=duckdb.__version__,warehouse_samples=samples,ingestion=stages,
        source_db_unchanged=True,reference_fields=len(refs),affinity=sorted(os.sched_getaffinity(0)))
    Path('consumer_profile_result.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    for mode in ('cli','batch'):
        print(mode,{k:round(median(r['results'][mode][k] for r in samples)/1e6,3) for k in ('wall_ns','total_cpu_ns')})
    for name,rr in stages.items():
        print(name,'wall ms',round(median(r['wall_ns'] for r in rr)/1e6,3),
            {k:round(median(r['parts_ns'][k] for r in rr)/1e6,3) for k in rr[0]['parts_ns']})
    print('read-only database hashes identical; all reports matched archive')
if __name__=='__main__':main()
