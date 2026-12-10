"""Matched native streaming write; exact reread versus input receipt verification."""
import json,os,random,sqlite3,subprocess,sys,tempfile
from contextlib import closing
from pathlib import Path
from statistics import median
from time import perf_counter_ns,process_time_ns
import duckdb
from knowledge_transport import rss,SCHEMAS
from transfer_profile import sha
from native_transport import write_native
from stream_transport import source_rows,fetch_rows,RowDigest
from digest_transport import verify_digest

CORPORA={'provenance-lean':'aee412392f3bbea1f87cd6c7f3f5ce6d8b93b1b73ec2208e70edf53585967041','veil':'f5305be9adf7b6f3ea0c2a9797e44a9db0a93a4161b1f4fe8c1b9e126214a9bc'}
MODES=('exact','digest')
CAP=65536
FILE_CAP=32*1024*1024

def worker(p,shape,mode):
    os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    names,types=zip(*(s.split() for s in SCHEMAS[shape].split(',')))
    baseline=rss()
    with tempfile.TemporaryDirectory(prefix='knowledge-digest-') as td:
        dest=Path(td)/'report.duckdb';parquet=str(Path(td)/'report.parquet')
        start=perf_counter_ns();cpu=process_time_ns()
        with closing(sqlite3.connect(p.as_uri()+'?mode=ro',uri=True)) as src:
            src.execute('PRAGMA cache_size=-2048');src.execute('PRAGMA temp_store=FILE');src.execute('BEGIN')
            nodes=src.execute('SELECT count(*) FROM nodes').fetchone()[0]
            edges=src.execute('SELECT count(*) FROM edges').fetchone()[0]
            expected_count=edges if shape=='flat' else nodes
            written=RowDigest()
            def observed():
                for row in source_rows(src,shape):
                    written.add(row);yield row
            with duckdb.connect(str(dest)) as db:
                db.execute("SET threads=1; SET memory_limit='256MB'")
                db.execute('CREATE TABLE report ('+SCHEMAS[shape]+')')
                t=perf_counter_ns();db.execute('BEGIN')
                transport=write_native(db,observed(),names,types,'ndjson',Path(td),file_cap=FILE_CAP,record_cap=CAP)
                db.execute('COMMIT');write_ns=perf_counter_ns()-t
                assert written.count==expected_count
                t=perf_counter_ns()
                db.execute('COPY (SELECT * FROM report ORDER BY ALL) TO ? (FORMAT PARQUET, COMPRESSION ZSTD)',[parquet]);db.execute('CHECKPOINT')
            export_ns=perf_counter_ns()-t
            t=perf_counter_ns();checks=[]
            with duckdb.connect(str(dest),read_only=True) as db:
                db.execute("SET threads=1; SET memory_limit='256MB'")
                a=db.execute('DESCRIBE SELECT * FROM report').fetchall();b=db.execute('DESCRIBE SELECT * FROM read_parquet(?)',[parquet]).fetchall()
                assert [r[:2] for r in a]==[r[:2] for r in b]==list(zip(names,types))
                for sql,args in [('SELECT * FROM report ORDER BY ALL',[]),('SELECT * FROM read_parquet(?) ORDER BY ALL',[parquet])]:
                    cursor=db.execute(sql,args)
                    oracle=source_rows(src,shape) if mode=='exact' else None
                    checks.append(verify_digest(fetch_rows(cursor,1),written.receipt(),types,CAP,oracle=oracle))
            verify_ns=perf_counter_ns()-t
        wall=perf_counter_ns()-start;cpu=process_time_ns()-cpu;peak=rss()
        assert checks==[written.receipt()]*2
        return dict(wall_ns=wall,cpu_ns=cpu,write_ns=write_ns,export_ns=export_ns,verify_ns=verify_ns,rss_peak_kib=peak,rss_before_kib=baseline,rows=expected_count,edges=edges,nodes=nodes,digest=written.receipt()[1],source_traversals=3 if mode=='exact' else 1,**transport)

def main(p,shape):
    before=sha(p);receipt=json.loads((p.parent/'verified.json').read_text());name=receipt['source_id'];assert CORPORA[name]==before
    rng=random.Random(15979);records=[]
    def run(m):return json.loads(subprocess.check_output([sys.executable,__file__,'worker',str(p),shape,m],text=True,timeout=60))
    for m in MODES:run(m)
    for _ in range(2):
        order=list(MODES);rng.shuffle(order)
        for seq in (order,order[::-1]):
            results={m:run(m) for m in seq}
            for k in ('digest','rows','edges','nodes','payload_bytes','max_payload_bytes','statements'):assert results['exact'][k]==results['digest'][k]
            records.append(dict(order=seq,results=results))
    for m in MODES:
        vals=[r['results'][m] for r in records]
        print(name,shape,m,'rows',vals[0]['rows'],'edges',vals[0]['edges'],{k:round(median(v[k] for v in vals)/1e6,3) for k in ('wall_ns','write_ns','export_ns','verify_ns')},'RSS_MiB',round(median(v['rss_peak_kib'] for v in vals)/1024,2),'digest',vals[0]['digest'],flush=True)
    assert before==sha(p)
    out=dict(duckdb=duckdb.__version__,python=sys.version.split()[0],source_id=name,artifact_identity=receipt['artifact_identity'],index_sha256=before,source_unchanged=True,shape=shape,records=records)
    Path('digest_transport_'+name+'_'+shape+'_result.json').write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
if __name__=='__main__':
    if sys.argv[1]=='worker':print(json.dumps(worker(Path(sys.argv[2]).resolve(),sys.argv[3],sys.argv[4])))
    else:main(Path(sys.argv[1]).resolve(),sys.argv[2])
