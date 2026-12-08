"""Actual analyzer-derived criteria, immutable graphs; no synthetic request edits."""
import gzip,json,hashlib,sys,os
from ast import literal_eval
from pathlib import Path
from collections import defaultdict,deque,Counter
from statistics import median
from random import Random
from time import thread_time_ns,perf_counter_ns
from compact import PackedDirect
from journal import JournalCache
from lazy_journal import LazyJournal

def sha(b):return hashlib.sha256(b).hexdigest()

def walk(graph,seeds):
    pending=list(seeds);seen=set()
    while pending:
        u=pending.pop()
        if u not in seen:
            seen.add(u);pending.extend(graph[u]-seen)
    return frozenset(seen)

def oracle(graph,seeds):
    seen=set(seeds);q=deque(seeds)
    while q:
        for v in graph[q.popleft()]:
            if v not in seen:seen.add(v);q.append(v)
    return frozenset(seen)

def report(seen):
    ns=[literal_eval(n) for n in seen]
    return {'reads':sorted({n[1] for n in ns if n[0]=='read'}),
            'writes':sorted({n[1] for n in ns if n[0]=='write'}),
            'initial_bytes':sorted({n[1] for n in ns if n[0]=='initial'}),
            'register_bytes':sorted({n[1] for n in ns if n[0]=='register'}),
            'guards':sorted([n[1],n[2]] for n in ns if n[0]=='guard'),
            'addresses':sorted(n[1] for n in ns if n[0]=='address'),
            'nodes':len(ns)}

def packet_cases():
    from theseus_semantic_evidence.cfg import verify_capture
    root=Path('../../tests/fixtures/cfg')
    manifest=json.loads((root/'manifest.json').read_text())
    for name in ('swap.bin.packet.json','swap_mov.bin.packet.json'):
        raw=(root/name).read_bytes();p=verify_capture(raw,manifest['packets'][name])
        ops=[op for b in p['blocks'] for op in b['ops']]
        g={op['id']:set() for op in ops}
        unresolved=[]
        for op in ops:
            for index,v in enumerate(op['inputs']):
                if 'def' in v:g[op['id']].add(v['def'])
                elif v['space']=='unique' and 'param' not in v:
                    # Do not silently interpret an unresolved unique as a known input.
                    marker='unresolved:'+op['id']+':'+str(index)
                    g[marker]=set();g[op['id']].add(marker);unresolved.append(marker)
        roots=[(op['code'],[op['id']]) for op in ops if op['code'] in ('RETURN','CBRANCH','LOAD','STORE')]
        yield 'ghidra-10392:'+name,g,roots,dict(source_sha256=sha(raw),operations=len(ops),
             unresolved_unique_inputs=len(unresolved),capture=p['capture'])

def rea_case(path):
    raw=Path(path).read_bytes();v=json.loads(raw)['normalized_result']['native_value_flow']
    assert v['available'] and not v['truncated'] and not v['limits_reached']
    assert all(v[k]==0 for k in ('omitted_operations_lower_bound','known_omitted_inputs','known_omitted_edges'))
    ops=v['operations'];g={op['id']:set() for op in ops}
    assert len(g)==len(ops)
    for e in v['def_use']:
        assert e['definition'] in g and e['use'] in g
        g[e['use']].add(e['definition'])
    roots=[(e['kind'],[e['operation']]) for e in v['effects']]
    assert all(s in g for _,ss in roots for s in ss)
    return 'rea-observed-def-use',g,roots,dict(source_sha256=sha(raw),operations=len(ops),
        captured_def_use=len(v['def_use']),effects=len(roots),limitations_count=len(v['limitations']))

def packed_multi(c,seeds):
    seen=front=c.mask(seeds)
    while front:
        bit=front&-front;front^=bit
        new=c.graph[bit.bit_length()-1]&~seen
        seen|=new;front|=new
    return c.result(seen)

MODES=('native_multi','packed_multi','packed_roots','journal','hit_always','hit_repeat16')
def solve(mode,g,roots):
    if mode=='native_multi':return [walk(g,ss) for _,ss in roots],{}
    if mode in ('packed_multi','packed_roots'):c=PackedDirect(g)
    elif mode=='journal':c=JournalCache(g,64,98,'sha')
    else:c=LazyJournal(g,64,98,'sha',hit_only=True,ghost=16 if mode=='hit_repeat16' else 0)
    if mode=='packed_multi':out=[packed_multi(c,ss) for _,ss in roots]
    else:out=[frozenset().union(*(c.query(s) for s in ss)) for _,ss in roots]
    return out,dict(c.stats)

def measure(group,items,rng):
    # All graphs reset per analysis; never reuse an entry across captures.
    counts=Counter(cases=len(items))
    for g,roots,want in items:
        counts['criteria']+=len(roots);counts['root_requests']+=sum(len(s) for _,s in roots)
        counts['unique_roots']+=len({u for _,ss in roots for u in ss})
        counts['vertices']+=len(g);counts['edges']+=sum(map(len,g.values()))
    audits={}
    for mode in MODES:
        stats=Counter()
        for g,roots,want in items:
            out,st=solve(mode,g,roots);assert out==want,(group,mode)
            stats.update(st)
        audits[mode]=dict(stats)
    rounds=[]
    for _ in range(3):
        order=list(MODES);rng.shuffle(order)
        for seq in (order,order[::-1]):
            results={}
            for mode in seq:
                start=perf_counter_ns();cpu=thread_time_ns()
                out=[solve(mode,g,roots)[0] for g,roots,_ in items]
                cpu=thread_time_ns()-cpu;wall=perf_counter_ns()-start
                assert all(a==b for a,(_,_,b) in zip(out,items))
                results[mode]=dict(cpu_ns=cpu,wall_ns=wall)
            rounds.append(dict(order=seq,results=results))
    med={m:median(r['results'][m]['cpu_ns'] for r in rounds) for m in MODES}
    print(group,dict(counts),{m:round(v/1e6,3) for m,v in med.items()},
          'hits', {m:audits[m].get('hits',0) for m in MODES},flush=True)
    return dict(group=group,counts=dict(counts),audits=audits,rounds=rounds,median_cpu_ns=med)

def main():
    allowed=sorted(os.sched_getaffinity(0));os.sched_setaffinity(0,{allowed[0]})
    raw=Path('capture_criteria.json.gz').read_bytes();x=json.loads(gzip.decompress(raw))
    groups=defaultdict(list);decoded={}
    for row in x['rows']:
        key=row['payload']
        if key not in decoded:
            d=x['payloads'][key];g={u:set(vs) for u,vs in d['graph'].items()}
            roots=[(k,ss) for k,ss,_ in d['criteria']]
            want=[oracle(g,ss) for _,ss in roots]
            assert all(report(a)==r for a,(_,_,r) in zip(want,d['criteria']))
            decoded[key]=(g,roots,want)
        groups[row['instruction']+':'+row['policy']].append(decoded[key])
    assert len(x['rows'])==1212
    rng=Random(15962)
    results=[measure(k,items,rng) for k,items in groups.items()]
    other=[]
    for name,g,roots,meta in packet_cases():
        want=[oracle(g,ss) for _,ss in roots]
        meta['criteria_reaching_unresolved_unique']=sum(any(n.startswith('unresolved:') for n in r) for r in want)
        other.append(dict(provenance=meta,**measure(name,[(g,roots,want)],rng)))
    if len(sys.argv)>1:
        name,g,roots,meta=rea_case(sys.argv[1])
        want=[oracle(g,ss) for _,ss in roots]
        other.append(dict(provenance=meta,**measure(name,[(g,roots,want)],rng)))
    out=dict(archive_sha256=sha(raw),groups=results,other=other,cpu_affinity=sorted(os.sched_getaffinity(0)))
    Path('practical_criteria_result.json').write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
    print('byte slice totals', {m:round(sum(r['median_cpu_ns'][m] for r in results)/1e6,3) for m in MODES})
    print('verified criterion results',sum(r['counts']['criteria']*7*len(MODES) for r in results+other))
if __name__=='__main__':main()
