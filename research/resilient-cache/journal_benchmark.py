"""Same finite workloads, actual dispatcher timings; memory measured separately."""
from pathlib import Path
from statistics import median
from time import perf_counter_ns
import json
import tracemalloc
from cache import ReachCache
from journal import JournalCache
from experiment import stream,expected

def run(factory,ops,want,measure=False):
    if measure:tracemalloc.start()
    c=factory()
    base=tracemalloc.get_traced_memory()[0] if measure else 0
    elapsed=0
    for (kind,u,v),answer in zip(ops,want):
        t=perf_counter_ns()
        if kind=='edit':c.replace(u,v);got=None
        else:got=c.query(u,v)
        elapsed+=perf_counter_ns()-t
        assert got==answer,(kind,u,v)
    mem=None
    if measure:
        current,peak=tracemalloc.get_traced_memory();tracemalloc.stop()
        mem={'baseline_bytes':base,'retained_growth_bytes':current-base,'peak_growth_bytes':peak-base}
    return elapsed,dict(c.stats),mem

def main():
    rows=[]
    for f in json.loads(Path(__file__).with_name('fixtures.json').read_text()):
        g,p=f['graph'],set(f['retained'])
        for rate in (0,32,4):
            ops=stream(g,p,rate);want=expected(g,p,ops)
            variants=[
                ('direct',lambda:ReachCache(g,0,'global',False,p)),
                ('global_sha_json',lambda:ReachCache(g,64,'global',True,p)),
                ('selective_sha_json',lambda:ReachCache(g,64,'selective',True,p)),
                ('selective_unchecked',lambda:ReachCache(g,64,'selective',False,p)),
                ('packed_direct',lambda:JournalCache(g,0,32,'crc',p)),
            ]
            for limit in (8,32,128):
                for checksum in ('crc','sha'):
                    variants.append((f'journal_{limit}_{checksum}',lambda l=limit,h=checksum:JournalCache(g,64,l,h,p)))
            for label,factory in variants:
                timings=[]
                for _ in range(3):
                    t,stats,_=run(factory,ops,want);timings.append(t)
                _,_,mem=run(factory,ops,want,True)
                rows.append(dict(fixture=f['fixture'],policy=f['policy'],edit_every=rate,variant=label,elapsed_ns=median(timings),stats=stats,memory=mem,queries=512,edits=len(ops)-512))
            print(f['fixture'],f['policy'],rate,flush=True)
    Path('journal_result.json').write_text(json.dumps(rows,indent=2,sort_keys=True)+'\n')
    print('profiles',len(rows),'verified_queries',len(rows)*512*4)
if __name__=='__main__':main()
