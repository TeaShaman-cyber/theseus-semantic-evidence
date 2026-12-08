"""Blocked paired timing and independent logical journal-work audit."""
from pathlib import Path
from statistics import median
from random import Random
from time import perf_counter_ns,thread_time_ns
from collections import Counter
import os,json
from journal import JournalCache
from lazy_journal import LazyJournal
from dormant import Dormant
from compact import PackedDirect
from cache import ReachCache
from experiment import expected
from feedback_benchmark import fixtures
from window_benchmark import panel
from lazy_journal_benchmark import workloads

def cases():
    for label,g,p,ops in workloads():
        if label.startswith(('fresh-','idle-','chain4096:','rep-movs:full:')):
            yield label,g,p,ops
    g,p=fixtures()
    for seed in (1592054,1592055):
        for scenario in ('cold','shape','hidden'):
            _,ops,_=panel(g,p,scenario,seed)[5]
            yield f'new-{scenario}:{seed}',g,p,ops

def strategies(g,p):
    return {
        'set_direct':lambda:ReachCache(g,0,'global',False,p),
        'packed_direct':lambda:PackedDirect(g,p),
        'journal':lambda:JournalCache(g,64,98,'sha',p),
        'dormant_compact16':lambda:Dormant(g,64,32,'sha',p,ghost=16),
        'hit_always':lambda:LazyJournal(g,64,98,'sha',p,hit_only=True),
        'lazy_repeat16':lambda:LazyJournal(g,64,98,'sha',p,ghost=16),
        'hit_repeat16':lambda:LazyJournal(g,64,98,'sha',p,ghost=16,hit_only=True),
    }

def execute(c,ops):
    got=[]
    for k,u,d in ops:
        if k=='edit':c.replace(u,d);got.append(None)
        else:got.append(c.query(u,d))
    return got

def timed(make,ops,want):
    t=perf_counter_ns();cpu=thread_time_ns()
    c=make();got=execute(c,ops)
    cpu=thread_time_ns()-cpu;wall=perf_counter_ns()-t
    assert got==want
    return dict(cpu_ns=cpu,wall_ns=wall)

def audit(make,ops,want):
    c=make()
    counts=Counter()
    if hasattr(c,'_read_journal') and not isinstance(c,(Dormant,PackedDirect)):
        read=c._read_journal;write=c._write_journal
        current='init'
        def checked():
            counts[current+'_reads']+=1
            counts[current+'_read_bytes']+=len(c.journal)
            return read()
        def written(base,body):
            counts[current+'_writes']+=1
            counts[current+'_write_bytes']+=8+len(body)
            return write(base,body)
        c._read_journal=checked;c._write_journal=written
        for (k,u,d),answer in zip(ops,want):
            current=k
            if k=='edit':c.replace(u,d);got=None
            else:got=c.query(u,d)
            assert got==answer
    else:assert execute(c,ops)==want
    return dict(stats=dict(c.stats),journal_work=dict(counts))

def main():
    allowed=sorted(os.sched_getaffinity(0));os.sched_setaffinity(0,{allowed[0]})
    rng=Random(15956);out=[]
    for label,g,p,ops in cases():
        want=expected(g,p,ops);vs=strategies(g,p)
        # One untimed warmup per strategy, then balanced reversed
        # order pairs in randomized blocks, same stream and fresh instances.
        for f in vs.values():assert execute(f(),ops)==want
        rounds=[]
        for _ in range(5):
            order=list(vs);rng.shuffle(order)
            for seq in (order,list(reversed(order))):
                rounds.append(dict(order=seq,results={a:timed(vs[a],ops,want) for a in seq}))
        audits={a:audit(f,ops,want) for a,f in vs.items()}
        for group in (('journal','hit_always'),('lazy_repeat16','hit_repeat16')):
            for k in ('hits','misses','stale','rollover','evicted','bypassed'):
                assert len({audits[a]['stats'].get(k,0) for a in group})==1,(label,k)
        out.append(dict(label=label,queries=sum(k=='query' for k,u,d in ops),
                        rounds=rounds,audits=audits))
        print(label,{a:round(median(r['results'][a]['cpu_ns'] for r in rounds)/1e6,3) for a in vs},flush=True)
    Path('paired_journal_result.json').write_text(json.dumps(dict(cpu_affinity=sorted(os.sched_getaffinity(0)),workloads=out),indent=2,sort_keys=True)+'\n')
    print('workloads',len(out),'oracle checks',sum(x['queries']*12*len(x['audits']) for x in out))
    for a in vs:
        print(a,{metric:round(sum(median(r['results'][a][metric] for r in x['rounds']) for x in out)/1e6,3) for metric in ('cpu_ns','wall_ns')})
    for base,new in (('lazy_repeat16','hit_repeat16'),('journal','hit_repeat16'),('journal','hit_always')):
        ratios=[median(r['results'][new]['cpu_ns']/r['results'][base]['cpu_ns'] for r in x['rounds']) for x in out]
        print(base,new,'workload median paired ratio',median(ratios),'wins',sum(v<1 for v in ratios),'range',min(ratios),max(ratios))
    for a in ('journal','hit_always','lazy_repeat16','hit_repeat16'):
        counts=Counter()
        for x in out:counts.update(x['audits'][a]['journal_work'])
        print(a,dict(counts))
if __name__=='__main__':main()
