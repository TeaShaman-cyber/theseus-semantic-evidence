"""Interleaved timing control for REP5/full, no memory tracing."""
from pathlib import Path
from statistics import median
from random import Random
import json
from cache import ReachCache
from journal import JournalCache
from journal_benchmark import run
from experiment import stream,expected

def main():
    f=next(f for f in json.loads(Path(__file__).with_name('fixtures.json').read_text()) if f['fixture']=='rep-movs' and f['policy']=='full')
    g,p=f['graph'],set(f['retained']);rng=Random(159)
    results=[]
    for rate in (0,32,4):
        ops=stream(g,p,rate);want=expected(g,p,ops)
        variants={
            'direct':lambda:ReachCache(g,0,'global',False,p),
            'selective_sha_json':lambda:ReachCache(g,64,'selective',True,p),
            'selective_unchecked':lambda:ReachCache(g,64,'selective',False,p),
            'packed_direct':lambda:JournalCache(g,0,32,'crc',p),
            'journal_32_crc':lambda:JournalCache(g,64,32,'crc',p),
            'journal_32_sha':lambda:JournalCache(g,64,32,'sha',p),
        }
        times={k:[] for k in variants}
        for _ in range(7):
            order=list(variants);rng.shuffle(order)
            for k in order:
                t,_,_=run(variants[k],ops,want);times[k].append(t)
        for k,ts in times.items():
            results.append(dict(edit_every=rate,variant=k,median_ns=median(ts),min_ns=min(ts),max_ns=max(ts),samples_ns=ts))
            print(rate,k,round(median(ts)/1e6,3),round(min(ts)/1e6,3),round(max(ts)/1e6,3),flush=True)
    Path('journal_repeat.json').write_text(json.dumps(results,indent=2,sort_keys=True)+'\n')
if __name__=='__main__':main()
