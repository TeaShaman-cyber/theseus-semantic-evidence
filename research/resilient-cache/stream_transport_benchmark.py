"""Compare end-to-end list vs stream vs native staged file, with exact source readback."""
import json,os,random,sqlite3,subprocess,sys,tempfile,tracemalloc
from contextlib import closing
from pathlib import Path
from statistics import median
from time import perf_counter_ns,process_time_ns
import duckdb
from knowledge_transport import digest,rss,SCHEMAS
from transfer_profile import sha
from native_transport import write_native
from atomic_transport import write_atomic
from stream_transport import source_rows,scan,verify,fetch_rows,RowDigest

CORPORA={'mathlib-order':'21a0ffca56ce196514435dc348807c68f27aabecbf63e308d5699c15cbe12d75','fixing-the-fixpoint':'fef59d2d69fe2b199367247d1a3fcb3d642e32d4ff2d8df78da099cd2841176d','provenance-lean':'aee412392f3bbea1f87cd6c7f3f5ce6d8b93b1b73ec2208e70edf53585967041'}
MODES=('list','stream','native')
CAP=65536
FILE_CAP=32*1024*1024

def worker(p,shape,mode,trace=False):
    os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    names,types=zip(*(s.split() for s in SCHEMAS[shape].split(',')))
    baseline=rss()
    if trace:tracemalloc.start()
    with tempfile.TemporaryDirectory(prefix='knowledge-stream-') as td:
        dest=Path(td)/'report.duckdb';parquet=str(Path(td)/'report.parquet')
        start=perf_counter_ns();cpu=process_time_ns()
        with closing(sqlite3.connect(p.as_uri()+'?mode=ro',uri=True)) as src:
            src.execute('PRAGMA cache_size=-2048');src.execute('PRAGMA temp_store=FILE');src.execute('BEGIN')
            nodes=src.execute('SELECT count(*) FROM nodes').fetchone()[0]
            edges=src.execute('SELECT count(*) FROM edges').fetchone()[0]
            expected_count=edges if shape=='flat' else nodes
            t=perf_counter_ns()
            rows=source_rows(src,shape)
            if mode=='list':rows=list(rows)
            prepare_ns=perf_counter_ns()-t
            written=RowDigest()
            def observed():
                for row in rows:
                    written.add(row);yield row
            with duckdb.connect(str(dest)) as db:
                db.execute("SET threads=1; SET memory_limit='256MB'")
                db.execute('CREATE TABLE report ('+SCHEMAS[shape]+')')
                t=perf_counter_ns()
                if mode=='native':
                    db.execute('BEGIN')
                    transport=write_native(db,observed(),names,types,'ndjson',Path(td),file_cap=FILE_CAP,record_cap=CAP)
                    db.execute('COMMIT')
                else:transport=write_atomic(db,observed(),names,types,CAP)
                write_ns=perf_counter_ns()-t
                assert written.count==expected_count
                t=perf_counter_ns()
                db.execute('COPY (SELECT * FROM report ORDER BY ALL) TO ? (FORMAT PARQUET, COMPRESSION ZSTD)',[parquet]);db.execute('CHECKPOINT')
            export_ns=perf_counter_ns()-t
            t=perf_counter_ns()
            with duckdb.connect(str(dest),read_only=True) as db:
                db.execute("SET threads=1; SET memory_limit='256MB'")
                a=db.execute('DESCRIBE SELECT * FROM report').fetchall();b=db.execute('DESCRIBE SELECT * FROM read_parquet(?)',[parquet]).fetchall()
                assert [r[:2] for r in a]==[r[:2] for r in b]==list(zip(names,types))
                for sql,args in [('SELECT * FROM report ORDER BY ALL',[]),('SELECT * FROM read_parquet(?) ORDER BY ALL',[parquet])]:
                    cursor=db.execute(sql,args)
                    if mode=='list':
                        actual=cursor.fetchall();assert actual==rows
                        assert (len(actual),digest(actual))==written.receipt();del actual
                    else:
                        assert verify(source_rows(src,shape),fetch_rows(cursor))==written.receipt()
            verify_ns=perf_counter_ns()-t
        wall=perf_counter_ns()-start;cpu=process_time_ns()-cpu;peak=rss()
        py_peak=tracemalloc.get_traced_memory()[1] if trace else None
        if trace:tracemalloc.stop()
        if mode!='native':assert transport['max_payload_bytes']<=CAP
        else:assert transport['max_payload_bytes']<=CAP and transport['payload_bytes']<=FILE_CAP
        return dict(wall_ns=wall,cpu_ns=cpu,prepare_ns=prepare_ns,write_ns=write_ns,export_ns=export_ns,verify_ns=verify_ns,rss_peak_kib=peak,rss_before_kib=baseline,python_traced_peak_bytes=py_peak,rows=expected_count,edges=edges,nodes=nodes,digest=written.receipt()[1],**transport)

def main(p,shape):
    before=sha(p);receipt=json.loads((p.parent/'verified.json').read_text());name=receipt['source_id'];assert CORPORA[name]==before
    rng=random.Random(15978);records=[]
    def run(m,trace=False):return json.loads(subprocess.check_output([sys.executable,__file__,'worker',str(p),shape,m,str(int(trace))],text=True,timeout=60))
    for m in MODES:run(m)
    order=list(MODES);rng.shuffle(order)
    for seq in (order,order[::-1],order[1:]+order[:1],(order[1:]+order[:1])[::-1]):
        results={m:run(m) for m in seq}
        assert len({v['digest'] for v in results.values()})==1
        for k in ('rows','edges','nodes','payload_bytes','max_payload_bytes','statements'):assert results['list'][k]==results['stream'][k]
        records.append(dict(order=seq,results=results))
    traced={m:run(m,True) for m in MODES}
    for m in MODES:
        vals=[r['results'][m] for r in records];assert traced[m]['digest']==vals[0]['digest']
        print(name,shape,m,'rows',vals[0]['rows'],'edges',vals[0]['edges'],{k:round(median(v[k] for v in vals)/1e6,3) for k in ('wall_ns','prepare_ns','write_ns','export_ns','verify_ns')},'RSS_MiB',round(median(v['rss_peak_kib'] for v in vals)/1024,2),'py_peak_MiB',round(traced[m]['python_traced_peak_bytes']/1048576,2),'bytes',vals[0]['payload_bytes'],'max',vals[0]['max_payload_bytes'],'stmts',vals[0]['statements'],flush=True)
    assert before==sha(p)
    out=dict(duckdb=duckdb.__version__,python=sys.version.split()[0],source_id=name,artifact_identity=receipt['artifact_identity'],index_sha256=before,source_unchanged=True,shape=shape,records=records,traced=traced)
    Path('stream_transport_'+name+'_'+shape+'_result.json').write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
if __name__=='__main__':
    if sys.argv[1]=='worker':print(json.dumps(worker(Path(sys.argv[2]).resolve(),sys.argv[3],sys.argv[4],bool(int(sys.argv[5])))))
    else:main(Path(sys.argv[1]).resolve(),sys.argv[2])
