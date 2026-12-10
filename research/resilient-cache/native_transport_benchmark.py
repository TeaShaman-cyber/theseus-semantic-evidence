"""Frozen independent graph pilot: strict bound parameters versus native COPY."""
import json,os,random,subprocess,sys,tempfile
from pathlib import Path
from statistics import median
from time import perf_counter_ns,process_time_ns
import duckdb
from knowledge_transport import load,expand_edges,digest,rss,SCHEMAS
from transfer_profile import sha
from strict_json import StrictJsonInsert
from native_transport import write_native,write_bounded,encode

MODES={'flat':('strict512','bounded64k','ndjson','csv'),'nested':('strict512','bounded64k','ndjson')}
SIZES=(64,512,1159)

def worker(p,shape,n,mode):
    os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    ids,_,groups=load(p)
    groups=groups[:n];edges=expand_edges(groups)
    rows=edges if shape=='flat' else groups
    names,types=zip(*(s.split() for s in SCHEMAS[shape].split(',')))
    expected=digest(rows)
    baseline=rss()
    with tempfile.TemporaryDirectory(prefix='knowledge-native-') as td:
        dest=Path(td)/'report.duckdb';parquet=str(Path(td)/'report.parquet')
        start=perf_counter_ns();cpu=process_time_ns()
        with duckdb.connect(str(dest)) as db:
            db.execute("SET threads=1; SET memory_limit='256MB'")
            db.execute('CREATE TABLE report ('+SCHEMAS[shape]+')')
            t=perf_counter_ns();db.execute('BEGIN')
            if mode=='strict512':
                StrictJsonInsert(db,512).executemany('INSERT INTO report VALUES (?,?,?,?,?)',rows)
                transport=None
            elif mode=='bounded64k':transport=write_bounded(db,rows,names,types,65536)
            else:transport=write_native(db,rows,names,types,mode,Path(td))
            db.execute('COMMIT');insert_ns=perf_counter_ns()-t
            db.execute('COPY (SELECT * FROM report ORDER BY ALL) TO ? (FORMAT PARQUET, COMPRESSION ZSTD)',[parquet]);db.execute('CHECKPOINT')
        with duckdb.connect(str(dest),read_only=True) as db:
            db.execute("SET threads=1; SET memory_limit='256MB'")
            actual=db.execute('SELECT * FROM report ORDER BY ALL').fetchall()
            assert actual==rows and digest(actual)==expected
            a=db.execute('DESCRIBE SELECT * FROM report').fetchall();b=db.execute('DESCRIBE SELECT * FROM read_parquet(?)',[parquet]).fetchall()
            assert [r[:2] for r in a]==[r[:2] for r in b]
            assert db.execute('SELECT * FROM read_parquet(?) ORDER BY ALL',[parquet]).fetchall()==rows
            if shape=='nested':assert expand_edges(actual)==edges and [r[0] for r in actual]==ids[:n]
        wall=perf_counter_ns()-start;cpu=process_time_ns()-cpu;peak=rss()
        if transport is None:
            # Untimed equivalent serialization census, not instrumented baseline.
            sizes=[2+sum(len(encode(r,names)) for r in rows[i:i+512])+len(rows[i:i+512])-1 for i in range(0,len(rows),512)]
            transport=dict(payload_bytes=sum(sizes),max_payload_bytes=max(sizes,default=0),statements=len(sizes))
        return dict(wall_ns=wall,cpu_ns=cpu,insert_ns=insert_ns,rss_peak_kib=peak,rss_before_kib=baseline,rows=len(rows),edges=len(edges),nodes=n,digest=expected,edge_digest=digest(edges),**transport)

def main(p,shape):
    before=sha(p);receipt=json.loads((p.parent/'verified.json').read_text())
    assert receipt['source_id']=='mathlib-order' and before=='21a0ffca56ce196514435dc348807c68f27aabecbf63e308d5699c15cbe12d75'
    rng=random.Random(15976);records=[]
    def run(n,m):return json.loads(subprocess.check_output([sys.executable,__file__,'worker',str(p),shape,str(n),m],text=True,timeout=30))
    for n in SIZES:
        for m in MODES[shape]:run(n,m)
        order=list(MODES[shape]);rng.shuffle(order)
        for seq in (order,order[::-1],order[1:]+order[:1],(order[1:]+order[:1])[::-1]):
            results={m:run(n,m) for m in seq}
            assert len({v['digest'] for v in results.values()})==1
            records.append(dict(nodes=n,order=seq,results=results))
        for m in MODES[shape]:
            vals=[r['results'][m] for r in records if r['nodes']==n]
            print(shape,n,m,'rows',vals[0]['rows'],'edges',vals[0]['edges'],'wall_ms',round(median(v['wall_ns'] for v in vals)/1e6,3),'insert_ms',round(median(v['insert_ns'] for v in vals)/1e6,3),'RSS_MiB',round(median(v['rss_peak_kib'] for v in vals)/1024,2),'bytes',vals[0]['payload_bytes'],'max',vals[0]['max_payload_bytes'],'stmts',vals[0]['statements'],flush=True)
    assert before==sha(p)
    out=dict(duckdb=duckdb.__version__,python=sys.version.split()[0],source_id=receipt['source_id'],artifact_identity=receipt['artifact_identity'],index_sha256=before,source_unchanged=True,shape=shape,records=records)
    Path('native_transport_'+shape+'_result.json').write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
if __name__=='__main__':
    if sys.argv[1]=='worker':print(json.dumps(worker(Path(sys.argv[2]).resolve(),sys.argv[3],int(sys.argv[4]),sys.argv[5])))
    else:main(Path(sys.argv[1]).resolve(),sys.argv[2])
