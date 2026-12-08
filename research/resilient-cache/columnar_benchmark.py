"""Compare report materialization transports without changing the report builder."""
import sys,json,os
from pathlib import Path
from statistics import median
from random import Random
from time import perf_counter_ns,process_time_ns
import duckdb
from transfer_profile import attach,sha,InsertBatch
from columnar_insert import ColumnarInsert

def run(root,scenarios,receipt,mode,transfer):
    with duckdb.connect() as db:
        attach(db,root)
        target={'row':lambda:db,'batch128':lambda:InsertBatch(db,128),
                'columns512':lambda:ColumnarInsert(db,512)}[mode]()
        start=perf_counter_ns();cpu=process_time_ns()
        actual=transfer.materialize(target,scenarios,max_depth=receipt['max_depth'])
        cpu=process_time_ns()-cpu;wall=perf_counter_ns()-start
        assert actual==receipt
        return dict(wall_ns=wall,cpu_ns=cpu)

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
    modes=['row','batch128','columns512'];rng=Random(15972)
    for m in modes:
        print('warmup',m,run(root,scenarios,ref,m,transfer),flush=True)
    samples=[]
    for _ in range(2):
        order=modes.copy();rng.shuffle(order)
        for seq in (order,order[::-1]):
            results={m:run(root,scenarios,ref,m,transfer) for m in seq}
            samples.append(dict(order=seq,results=results))
            print('round',len(samples),{m:round(v['wall_ns']/1e6,3) for m,v in results.items()},flush=True)
    assert before==[sha(p) for p in files]
    out=dict(duckdb=duckdb.__version__,counts=ref['counts'],source_analyzer_sha256=ref['analyzer_sha256'],
             logical_sha256=ref['logical_sha256'],samples=samples,source_files_unchanged=True,
             verified_builds=len(modes)*(len(samples)+1))
    Path('columnar_result.json').write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
    for m in modes:
        print(m,{k:round(median(r['results'][m][k] for r in samples)/1e6,3) for k in ('wall_ns','cpu_ns')})
    print('all builds exactly match archived receipt',out['verified_builds'])
if __name__=='__main__':main()
