"""Profile the existing bounded report builder on its archived inputs.
All new output tables live in an in-memory database; source attachments read-only.
No new execution scenarios or changes to transfer semantics.
"""
import json,sys,os,hashlib
from pathlib import Path
from statistics import median
from random import Random
from time import perf_counter_ns,process_time_ns
from collections import Counter
from unittest.mock import patch
import duckdb

def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()

class InsertBatch:
    """Narrow adapter for the donor's parameterized report INSERTs."""
    def __init__(self,db,chunk=128):
        self.db=db;self.chunk=chunk
    def execute(self,*args,**kw):return self.db.execute(*args,**kw)
    def executemany(self,q,rows):
        # Only the builder's fixed INSERT INTO ... VALUES (?,...) statement.
        prefix,sep,values=q.partition(' VALUES ')
        assert sep and prefix.startswith('INSERT INTO ') and values.startswith('(') and values.endswith(')')
        width=len(rows[0])
        assert values=='('+','.join('?' for _ in range(width))+')'
        for i in range(0,len(rows),self.chunk):
            batch=rows[i:i+self.chunk]
            assert all(len(r)==width for r in batch)
            self.db.execute(prefix+' VALUES '+','.join([values]*len(batch)),[x for r in batch for x in r])

def attach(db,root):
    db.execute("SET threads=2; SET memory_limit='768MB'")
    for alias,path in [('g','r17-graph/graph.duckdb'),('d','r17-dataflow/dataflow.duckdb')]:
        p=str(root/path).replace("'","''")
        db.execute(f"ATTACH '{p}' AS {alias} (READ_ONLY)")
    for alias,names in [('g',('graph_nodes','graph_edges','graph_context_calls','graph_memory','graph_manifest')),('d',('typed_pcode','dataflow_manifest'))]:
        for name in names:db.execute(f'CREATE TEMP VIEW {name} AS SELECT * FROM {alias}.{name}')

def timed_run(root,scenarios,receipt,mode,transfer):
    with duckdb.connect() as db:
        attach(db,root)
        target=db if mode=='row' else InsertBatch(db)
        t=perf_counter_ns();c=process_time_ns()
        actual=transfer.materialize(target,scenarios,max_depth=receipt['max_depth'])
        cpu=process_time_ns()-c;wall=perf_counter_ns()-t
        assert actual==receipt
        return dict(wall_ns=wall,cpu_ns=cpu)

def stage_run(root,scenarios,receipt,transfer):
    phases=Counter()
    def wrap(name,fn):
        def measured(*a,**kw):
            t=perf_counter_ns()
            try:return fn(*a,**kw)
            finally:phases[name]+=perf_counter_ns()-t
        return measured
    with duckdb.connect() as db:
        attach(db,root)
        with patch.object(transfer,'source_model',wrap('load_model',transfer.source_model)),patch.object(transfer,'scenario_rows',wrap('compute_and_report_rows',transfer.scenario_rows)),patch.object(transfer,'rows_digest',wrap('readback_digest',transfer.rows_digest)):
            t=perf_counter_ns()
            assert transfer.materialize(db,scenarios,max_depth=receipt['max_depth'])==receipt
            total=perf_counter_ns()-t
        phases['materialize_other']=total-sum(phases.values())
        return dict(total_ns=total,phases_ns=dict(phases))

def main():
    root=Path(sys.argv[1]).resolve();sys.path.insert(0,str(Path(sys.argv[2]).resolve()))
    import transfer
    receipt=json.loads((root/'r17-transfer/manifest.json').read_text())
    assert sha(Path(transfer.__file__))==receipt['analyzer_sha256']
    files=[root/p for p in ('r17-graph/graph.duckdb','r17-dataflow/dataflow.duckdb','r17-transfer/transfer.duckdb')]
    before=[sha(p) for p in files]
    with duckdb.connect(str(files[-1]),read_only=True) as db:
        rows=db.execute('SELECT scenario,root,entry,evidence FROM transfer_scenarios ORDER BY scenario').fetchall()
        scenarios=[dict(name=n,root=r,entry=[[k,1,v] for k,v in sorted(m.items())],evidence=e) for n,r,m,e in rows]
    os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    # Baseline reproduction first, same archived scenarios, no new input search.
    timed_run(root,scenarios,receipt,'row',transfer)
    timed_run(root,scenarios,receipt,'batch',transfer)
    phases=[stage_run(root,scenarios,receipt,transfer) for _ in range(3)]
    rng=Random(15971);samples=[]
    for _ in range(3):
        order=['row','batch'];rng.shuffle(order)
        for seq in (order,order[::-1]):
            results={m:timed_run(root,scenarios,receipt,m,transfer) for m in seq}
            samples.append(dict(order=seq,results=results))
    assert before==[sha(p) for p in files]
    out=dict(duckdb=duckdb.__version__,counts=receipt['counts'],source_analyzer_sha256=receipt['analyzer_sha256'],
             logical_sha256=receipt['logical_sha256'],phases=phases,samples=samples,source_files_unchanged=True)
    Path('transfer_profile_result.json').write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
    print('counts',receipt['counts'],'all builds match archived logical digest')
    print('phases ms',{k:round(median(p['phases_ns'][k] for p in phases)/1e6,3) for k in phases[0]['phases_ns']})
    for m in ('row','batch'):
        print(m,{k:round(median(r['results'][m][k] for r in samples)/1e6,3) for k in ('wall_ns','cpu_ns')})
    print('source DB SHA readback unchanged')
if __name__=='__main__':main()
