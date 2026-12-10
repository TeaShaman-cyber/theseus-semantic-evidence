"""Profile existing archived report readback only; no new analysis or source changes."""
import json,os,subprocess,sys,tempfile
from pathlib import Path
from random import Random
from statistics import median
from time import perf_counter_ns,process_time_ns
import duckdb
from transfer_profile import sha
from report_verification import ident,legacy_digest,stream_digest,check_schema,exact_counts

MODES=('legacy','stream','combined')

def worker(source,parquets,mode):
    os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    receipt=json.loads((source.parent/'manifest.json').read_text())
    start=perf_counter_ns();cpu=process_time_ns();phases=dict(manifest_ns=0,digest_ns=0,schema_ns=0,exact_ns=0)
    t=perf_counter_ns()
    with duckdb.connect(str(source),read_only=True) as db:
        db.execute("SET threads=1; SET memory_limit='256MB'")
        connect=perf_counter_ns()-t
        t=perf_counter_ns();assert json.loads(db.execute('select metadata from transfer_manifest').fetchone()[0])==receipt;phases['manifest_ns']+=perf_counter_ns()-t
        for table,count in sorted(receipt['counts'].items()):
            p=parquets/(table+'.parquet');t=perf_counter_ns()
            digest=legacy_digest(db,table) if mode=='legacy' else stream_digest(db,table)
            assert digest==(count,receipt['table_sha256'][table]);phases['digest_ns']+=perf_counter_ns()-t
            t=perf_counter_ns();check_schema(db,table,p);phases['schema_ns']+=perf_counter_ns()-t
            t=perf_counter_ns();assert exact_counts(db,table,p,mode=='combined')==(0,0);phases['exact_ns']+=perf_counter_ns()-t
    wall=perf_counter_ns()-start
    return dict(wall_ns=wall,cpu_ns=process_time_ns()-cpu,connect_ns=connect,close_other_ns=wall-connect-sum(phases.values()),**phases)

def main(root,donor):
    source=root/'transfer.duckdb';manifest=root/'manifest.json';before=sha(source);manifest_hash=sha(manifest)
    ref=json.loads(manifest.read_text());assert sha(donor/'transfer.py')==ref['analyzer_sha256'];assert sha(donor/'dataflow.py')=='21dfb163bda35dbd5c580616e1bc4394a3a8d44552327963b23a0cc0384ec030'
    os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    records=[];rng=Random(15980)
    with tempfile.TemporaryDirectory(prefix='report-verification-') as td:
        dest=Path(td)
        with duckdb.connect(str(source),read_only=True) as db:
            db.execute("SET threads=1; SET memory_limit='256MB'")
            for table in sorted(ref['counts']):db.execute(f'COPY (SELECT * FROM {ident(table)} ORDER BY ALL) TO ? (FORMAT PARQUET, COMPRESSION ZSTD)',[str(dest/(table+'.parquet'))])
        parquet_bytes=sum(p.stat().st_size for p in dest.glob('*.parquet'))
        def run(m):return json.loads(subprocess.check_output([sys.executable,__file__,'worker',str(source),str(dest),m],text=True,timeout=30))
        for m in MODES:run(m)
        for _ in range(3):
            order=list(MODES);rng.shuffle(order)
            for seq in (order,order[::-1]):
                results={m:run(m) for m in seq};records.append(dict(order=seq,results=results))
                print({m:round(v['wall_ns']/1e6,2) for m,v in results.items()},flush=True)
    assert sha(source)==before and sha(manifest)==manifest_hash
    out=dict(duckdb=duckdb.__version__,python=sys.version.split()[0],source_sha256=before,manifest_sha256=manifest_hash,analyzer_sha256=ref['analyzer_sha256'],logical_sha256=ref['logical_sha256'],counts=ref['counts'],source_unchanged=True,parquet_bytes=parquet_bytes,records=records)
    Path('report_verification_result.json').write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
    for m in MODES:
        vals=[r['results'][m] for r in records];print(m,{k:round(median(v[k] for v in vals)/1e6,3) for k in vals[0]},flush=True)
if __name__=='__main__':
    if sys.argv[1]=='worker':print(json.dumps(worker(Path(sys.argv[2]),Path(sys.argv[3]),sys.argv[4])))
    else:main(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
