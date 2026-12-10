"""Matched two-pass vs owned-transaction one-pass pilot, two fixed corpora."""
import json,os,random,subprocess,sys,tempfile
from pathlib import Path
from statistics import median
from time import perf_counter_ns,process_time_ns
import duckdb
from knowledge_transport import load,expand_edges,digest,rss,SCHEMAS
from transfer_profile import sha
from native_transport import write_bounded
from atomic_transport import write_atomic

CORPORA={'mathlib-order':'21a0ffca56ce196514435dc348807c68f27aabecbf63e308d5699c15cbe12d75','fixing-the-fixpoint':'fef59d2d69fe2b199367247d1a3fcb3d642e32d4ff2d8df78da099cd2841176d'}
MODES=('two','one')
CAP=65536

def worker(p,shape,mode):
    os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    ids,edges,groups=load(p)
    rows=edges if shape=='flat' else groups
    names,types=zip(*(s.split() for s in SCHEMAS[shape].split(',')))
    expected=digest(rows);baseline=rss()
    with tempfile.TemporaryDirectory(prefix='knowledge-atomic-') as td:
        dest=Path(td)/'report.duckdb';parquet=str(Path(td)/'report.parquet')
        start=perf_counter_ns();cpu=process_time_ns()
        with duckdb.connect(str(dest)) as db:
            db.execute("SET threads=1; SET memory_limit='256MB'")
            db.execute('CREATE TABLE report ('+SCHEMAS[shape]+')')
            t=perf_counter_ns()
            if mode=='one':transport=write_atomic(db,iter(rows),names,types,CAP)
            else:
                db.execute('BEGIN')
                assert tuple((r[0],r[1]) for r in db.execute('DESCRIBE report').fetchall())==tuple(zip(names,types))
                transport=write_bounded(db,rows,names,types,CAP);db.execute('COMMIT')
            insert_ns=perf_counter_ns()-t
            db.execute('COPY (SELECT * FROM report ORDER BY ALL) TO ? (FORMAT PARQUET, COMPRESSION ZSTD)',[parquet]);db.execute('CHECKPOINT')
        with duckdb.connect(str(dest),read_only=True) as db:
            db.execute("SET threads=1; SET memory_limit='256MB'")
            actual=db.execute('SELECT * FROM report ORDER BY ALL').fetchall()
            assert actual==rows and digest(actual)==expected
            a=db.execute('DESCRIBE SELECT * FROM report').fetchall();b=db.execute('DESCRIBE SELECT * FROM read_parquet(?)',[parquet]).fetchall()
            assert [r[:2] for r in a]==[r[:2] for r in b]
            assert db.execute('SELECT * FROM read_parquet(?) ORDER BY ALL',[parquet]).fetchall()==rows
            if shape=='nested':assert expand_edges(actual)==edges and [r[0] for r in actual]==ids
        wall=perf_counter_ns()-start;cpu=process_time_ns()-cpu;peak=rss()
        assert transport['max_payload_bytes']<=CAP
        return dict(wall_ns=wall,cpu_ns=cpu,insert_ns=insert_ns,rss_peak_kib=peak,rss_before_kib=baseline,rows=len(rows),edges=len(edges),nodes=len(ids),digest=expected,edge_digest=digest(edges),**transport)

def main(p):
    before=sha(p);receipt=json.loads((p.parent/'verified.json').read_text());name=receipt['source_id']
    assert CORPORA[name]==before
    rng=random.Random(15977);records=[]
    def run(shape,m):return json.loads(subprocess.check_output([sys.executable,__file__,'worker',str(p),shape,m],text=True,timeout=30))
    for shape in SCHEMAS:
        for m in MODES:run(shape,m)
        for _ in range(2):
            order=list(MODES);rng.shuffle(order)
            for seq in (order,order[::-1]):
                results={m:run(shape,m) for m in seq}
                for key in ('digest','edge_digest','payload_bytes','max_payload_bytes','statements','rows','edges','nodes'):
                    assert results['one'][key]==results['two'][key]
                records.append(dict(shape=shape,order=seq,results=results))
        for m in MODES:
            vals=[r['results'][m] for r in records if r['shape']==shape]
            print(name,shape,m,'rows',vals[0]['rows'],'edges',vals[0]['edges'],'wall_ms',round(median(v['wall_ns'] for v in vals)/1e6,3),'insert_ms',round(median(v['insert_ns'] for v in vals)/1e6,3),'RSS_MiB',round(median(v['rss_peak_kib'] for v in vals)/1024,2),'bytes',vals[0]['payload_bytes'],'max',vals[0]['max_payload_bytes'],'stmts',vals[0]['statements'],flush=True)
    assert before==sha(p)
    assert len({v['edge_digest'] for r in records for v in r['results'].values()})==1
    out=dict(duckdb=duckdb.__version__,python=sys.version.split()[0],source_id=name,artifact_identity=receipt['artifact_identity'],index_sha256=before,source_unchanged=True,records=records)
    Path('atomic_transport_'+name+'_result.json').write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
if __name__=='__main__':
    if sys.argv[1]=='worker':print(json.dumps(worker(Path(sys.argv[2]).resolve(),sys.argv[3],sys.argv[4])))
    else:main(Path(sys.argv[1]).resolve())
