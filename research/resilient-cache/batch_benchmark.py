"""Actual prior report criteria and private EC data; only aggregate results persist."""
from pathlib import Path
from collections import Counter,defaultdict
from random import Random
from statistics import median
from time import thread_time_ns,perf_counter_ns
from hashlib import sha256
import gzip,json,os,sys,tracemalloc
from practical_criteria import oracle,walk,packet_cases,rea_case,report
from firmware_corpus_audit import sql,E490_TARGET
from batch_criteria import delta,condense
from theseus_semantic_evidence.cfg import verify_capture

def direct(g,roots):
    return [walk(g,ss) for _,ss in roots],{}
MODES={'direct':direct,'delta':delta,'condense':condense}

def cases(warehouse,packets,rea):
    data=json.loads(gzip.decompress(Path('capture_criteria.json.gz').read_bytes()))
    groups=defaultdict(list);decoded={}
    for row in data['rows']:
        key=row['payload']
        if key not in decoded:
            d=data['payloads'][key];g={u:set(vs) for u,vs in d['graph'].items()}
            roots=[(k,ss) for k,ss,_ in d['criteria']]
            want=[oracle(g,ss) for _,ss in roots]
            assert all(report(a)==r for a,(_,_,r) in zip(want,d['criteria']))
            decoded[key]=(g,roots,want)
        groups[row['instruction']+':'+row['policy']].append(decoded[key])
    for name,items in groups.items():yield name,items
    for name,g,roots,_ in packet_cases():
        yield name,[(g,roots,[oracle(g,ss) for _,ss in roots])]
    name,g,roots,_=rea_case(rea)
    yield name,[(g,roots,[oracle(g,ss) for _,ss in roots])]
    items=[]
    for f in sorted(Path(packets).glob('*.packet.json')):
        raw=f.read_bytes();x=json.loads(raw)
        assert x['target_sha256']==E490_TARGET and x['language']=='NDS32:LE:32:default'
        p=verify_capture(raw,{'sha256':sha256(raw).hexdigest(),
             'identity':{k:x[k] for k in ('capture','target_sha256','language','compiler','procedure')}})
        ops=[o for b in p['blocks'] for o in b['ops']]
        g={o['id']:set() for o in ops}
        for o in ops:
            for i,v in enumerate(o['inputs']):
                if 'def' in v:g[o['id']].add(v['def'])
                elif v['space']=='unique' and 'param' not in v:
                    marker='unresolved:'+o['id']+':'+str(i)
                    g[marker]=set();g[o['id']].add(marker)
        roots=[(o['code'],[o['id']]) for o in ops if o['code'] in
            ('RETURN','CBRANCH','LOAD','STORE','CALL','CALLIND','BRANCHIND','CALLOTHER')]
        items.append((g,roots,[oracle(g,ss) for _,ss in roots]))
    assert len(items)==11
    yield 'e490-nds32-explicit-def-use',items
    db=Path(warehouse)/'r17-graph/graph.duckdb'
    g={r['pc']:set() for r in sql(db,'select pc from graph_nodes order by pc')}
    for r in sql(db,"select distinct src,dst from graph_edges where status='IN_SCOPE' order by src,dst"):
        assert r['dst'] in g
        g[r['src']].add(r['dst'])
    roots=[('root',[r['pc']]) for r in sql(db,'select pc from graph_roots order by pc')]
    members=defaultdict(set)
    for r in sql(db,'select root,pc from graph_membership'):
        members[r['root']].add(r['pc'])
    want=[oracle(g,ss) for _,ss in roots]
    assert want==[frozenset(members[ss[0]]) for _,ss in roots]
    yield 'l14-seed-scoped-candidate-flow',[(g,roots,want)]

def measure(name,items,rng):
    audits={}
    for mode,f in MODES.items():
        stats=Counter()
        for g,roots,want in items:
            out,st=f(g,roots);assert out==want,(name,mode)
            if mode=='direct':st=dict(edge_scans=sum(len(g[u]) for s in want for u in s),
                                       marked=sum(map(len,want)))
            stats.update(st)
        audits[mode]=dict(stats)
    samples=[]
    for _ in range(3):
        order=list(MODES);rng.shuffle(order)
        for seq in (order,order[::-1]):
            results={}
            for mode in seq:
                f=MODES[mode];start=perf_counter_ns();cpu=thread_time_ns()
                out=[f(g,roots)[0] for g,roots,_ in items]
                cpu=thread_time_ns()-cpu;wall=perf_counter_ns()-start
                assert all(a==b for a,(_,_,b) in zip(out,items))
                results[mode]=dict(cpu_ns=cpu,wall_ns=wall)
            samples.append(dict(order=seq,results=results))
    mem={}
    # Separate per-report peak (input graph already allocated, output included).
    for mode,f in MODES.items():
        peaks=[]
        for g,roots,want in items:
            tracemalloc.start()
            out,_=f(g,roots)
            peak=tracemalloc.get_traced_memory()[1];tracemalloc.stop()
            assert out==want;peaks.append(peak)
        mem[mode]=dict(median_peak_bytes=median(peaks),max_peak_bytes=max(peaks))
    counts=dict(cases=len(items),criteria=sum(len(r) for _,r,_ in items),
                memberships=sum(sum(map(len,w)) for _,_,w in items),
                union=sum(len(set().union(*w)) for _,_,w in items))
    med={m:median(r['results'][m]['cpu_ns'] for r in samples) for m in MODES}
    print(name,counts,{m:round(v/1e6,3) for m,v in med.items()},'scans',{m:s['edge_scans'] for m,s in audits.items()},'peak',mem,flush=True)
    return dict(group=name,counts=counts,median_cpu_ns=med,audits=audits,rounds=samples,memory=mem)
def main():
    os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    rng=Random(15964)
    rows=[measure(n,i,rng) for n,i in cases(*sys.argv[1:])]
    Path('batch_result.json').write_text(json.dumps(rows,indent=2,sort_keys=True)+'\n')
    print('checks',sum(r['counts']['criteria']*8*len(MODES) for r in rows))
    print('byte totals',{m:round(sum(r['median_cpu_ns'][m] for r in rows[:16])/1e6,3) for m in MODES})
if __name__=='__main__':main()
