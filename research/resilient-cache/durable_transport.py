"""Rebuild existing archived report, persist, export, reopen and verify.
Temporary private files only, no source changes or new analysis inputs.
"""
import json,sys,os,tempfile
from pathlib import Path
from statistics import median
from random import Random
from time import perf_counter_ns,process_time_ns
import duckdb
from transfer_profile import attach,sha,InsertBatch
from json_insert import JsonInsert
from strict_json import StrictJsonInsert

def run(root,scenarios,receipt,mode,transfer):
    with tempfile.TemporaryDirectory(prefix='evidence-transport-') as td:
        dest=Path(td)/'report.duckdb'
        start=perf_counter_ns();cpu=process_time_ns()
        with duckdb.connect(str(dest)) as db:
            attach(db,root)
            target={'batch128':lambda:InsertBatch(db,128),'json512':lambda:JsonInsert(db,512),
                    'strict512':lambda:StrictJsonInsert(db,512)}[mode]()
            t=perf_counter_ns()
            actual=transfer.materialize(target,scenarios,max_depth=receipt['max_depth'])
            assert actual==receipt
            materialize=perf_counter_ns()-t
            t=perf_counter_ns()
            for table in transfer.TABLES:
                db.execute(f'COPY (SELECT * FROM {table} ORDER BY ALL) TO ? (FORMAT PARQUET, COMPRESSION ZSTD)',[str(Path(td)/(table+'.parquet'))])
            export=perf_counter_ns()-t
            db.execute('CHECKPOINT')
        persist=perf_counter_ns()-start-materialize-export
        t=perf_counter_ns()
        with duckdb.connect(str(dest),read_only=True) as db:
            assert json.loads(db.execute('select metadata from transfer_manifest').fetchone()[0])==receipt
            for table in transfer.TABLES:
                assert transfer.rows_digest(db,table)==(receipt['counts'][table],receipt['table_sha256'][table])
                p=str(Path(td)/(table+'.parquet'))
                a=db.execute(f'DESCRIBE SELECT * FROM {table}').fetchall()
                b=db.execute('DESCRIBE SELECT * FROM read_parquet(?)',[p]).fetchall()
                assert [r[:2] for r in a]==[r[:2] for r in b]
                for left,right in ((table,'read_parquet(?)'),('read_parquet(?)',table)):
                    assert db.execute(f'SELECT count(*) FROM (SELECT * FROM {left} EXCEPT ALL SELECT * FROM {right})',[p]).fetchone()[0]==0
        verify=perf_counter_ns()-t
        wall=perf_counter_ns()-start;cpu=process_time_ns()-cpu
        return dict(wall_ns=wall,cpu_ns=cpu,materialize_ns=materialize,export_ns=export,
                    connect_checkpoint_close_ns=persist,reopen_verify_ns=verify,
                    database_bytes=dest.stat().st_size,parquet_bytes=sum(p.stat().st_size for p in Path(td).glob('*.parquet')))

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
    modes=['batch128','json512','strict512'];rng=Random(15974)
    for m in modes:
        run(root,scenarios,ref,m,transfer)
    samples=[]
    for _ in range(2):
        order=modes.copy();rng.shuffle(order)
        for seq in (order,order[::-1]):
            results={m:run(root,scenarios,ref,m,transfer) for m in seq}
            samples.append(dict(order=seq,results=results))
            print('round',len(samples),{m:round(v['wall_ns']/1e6,3) for m,v in results.items()},flush=True)
    assert before==[sha(p) for p in files]
    out=dict(duckdb=duckdb.__version__,counts=ref['counts'],source_analyzer_sha256=ref['analyzer_sha256'],
             logical_sha256=ref['logical_sha256'],samples=samples,source_files_unchanged=True,verified_builds=len(modes)*(len(samples)+1))
    Path('durable_transport_result.json').write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
    for m in modes:
        print(m,{k:round(median(r['results'][m][k] for r in samples)/(1e6 if k.endswith('_ns') else 1),3) for k in samples[0]['results'][m]})
    print('all builds exactly match archived receipt, reopened table digests and Parquet schema/multisets',out['verified_builds'])
if __name__=='__main__':main()
