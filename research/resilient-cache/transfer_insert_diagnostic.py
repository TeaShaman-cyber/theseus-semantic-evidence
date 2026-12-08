"""One separate instrumented build per route to locate database write costs."""
import sys,json,os
from pathlib import Path
from collections import Counter
from time import perf_counter_ns
from transfer_profile import attach,InsertBatch,sha
import duckdb

class Measured:
    def __init__(self,target):
        self.target=target;self.phases=Counter()
    def execute(self,*a,**kw):
        t=perf_counter_ns()
        try:return self.target.execute(*a,**kw)
        finally:self.phases['execute_ns']+=perf_counter_ns()-t
    def executemany(self,*a,**kw):
        t=perf_counter_ns()
        try:return self.target.executemany(*a,**kw)
        finally:self.phases['insert_ns']+=perf_counter_ns()-t

def main():
    root=Path(sys.argv[1]).resolve();sys.path.insert(0,str(Path(sys.argv[2]).resolve()))
    import transfer
    ref=json.loads((root/'r17-transfer/manifest.json').read_text())
    assert sha(Path(transfer.__file__))==ref['analyzer_sha256']
    files=[root/p for p in ('r17-graph/graph.duckdb','r17-dataflow/dataflow.duckdb','r17-transfer/transfer.duckdb')]
    before=[sha(p) for p in files]
    with duckdb.connect(str(files[-1]),read_only=True) as db:
        scenarios=[dict(name=n,root=r,entry=[[k,1,v] for k,v in sorted(m.items())],evidence=e) for n,r,m,e in db.execute('SELECT scenario,root,entry,evidence FROM transfer_scenarios ORDER BY scenario').fetchall()]
    os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    out={}
    for mode in ('row','batch'):
        with duckdb.connect() as db:
            attach(db,root);m=Measured(db if mode=='row' else InsertBatch(db))
            t=perf_counter_ns();actual=transfer.materialize(m,scenarios,max_depth=ref['max_depth']);elapsed=perf_counter_ns()-t
            assert actual==ref
            out[mode]=dict(m.phases,total_ns=elapsed)
    assert before==[sha(p) for p in files]
    Path('transfer_insert_diagnostic_result.json').write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
    print({k:{a:round(b/1e6,3) for a,b in v.items()} for k,v in out.items()})
if __name__=='__main__':main()
