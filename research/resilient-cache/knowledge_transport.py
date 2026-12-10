"""Read-only independent KnowledgeOps transport pilot; only aggregate receipts persisted."""
import hashlib,json,os,random,resource,sqlite3,subprocess,sys,tempfile
from pathlib import Path
from statistics import median
from time import perf_counter_ns,process_time_ns
from collections import defaultdict
import duckdb
from transfer_profile import InsertBatch,sha
from json_insert import JsonInsert
from strict_json import StrictJsonInsert

MODES=('batch128','json512','strict512')
SCHEMAS={'flat':'source_id VARCHAR,target_id VARCHAR,relation VARCHAR,evidence_grade VARCHAR,producer VARCHAR',
         'nested':'source_id VARCHAR,target_ids VARCHAR[],relations VARCHAR[],grades VARCHAR[],producers VARCHAR[]'}

def group_edges(ids,edges):
    groups={i:[] for i in ids}
    if len(groups)!=len(ids):raise ValueError('duplicate node')
    for i,*rest in edges:
        if i not in groups or len(rest)!=4:raise ValueError('unknown source or shape')
        groups[i].append(rest)
    return [(i,*[[r[k] for r in group] for k in range(4)]) for i,group in groups.items()]

def expand_edges(rows):
    out=[];seen=set()
    for i,*cols in rows:
        if i in seen or len(cols)!=4 or len({len(c) for c in cols})!=1:raise ValueError('invalid adjacency')
        seen.add(i);out.extend((i,*row) for row in zip(*cols))
    return out

def digest(rows):
    return hashlib.sha256(json.dumps(rows,ensure_ascii=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()

def load(p):
    with sqlite3.connect(p.as_uri()+'?mode=ro',uri=True) as db:
        db.execute('BEGIN')
        ids=[r[0] for r in db.execute('SELECT id FROM nodes ORDER BY id')]
        edges=db.execute('SELECT source_id,target_id,relation,evidence_grade,producer FROM edges ORDER BY 1,2,3,4,5').fetchall()
    if not ids or not edges:raise ValueError('empty source')
    grouped=group_edges(ids,edges)
    assert expand_edges(grouped)==edges
    return ids,edges,grouped

def rss():return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss

def worker(p,shape,mode):
    os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    ids,edges,grouped=load(p)
    rows=edges if shape=='flat' else grouped
    expected=digest(rows);baseline=rss()
    with tempfile.TemporaryDirectory(prefix='knowledge-transport-') as td:
        dest=Path(td)/'report.duckdb';parquet=str(Path(td)/'report.parquet')
        start=perf_counter_ns();cpu=process_time_ns()
        with duckdb.connect(str(dest)) as db:
            db.execute("SET threads=1; SET memory_limit='256MB'")
            db.execute('CREATE TABLE report ('+SCHEMAS[shape]+')')
            writer={'batch128':lambda:InsertBatch(db,128),'json512':lambda:JsonInsert(db,512),'strict512':lambda:StrictJsonInsert(db,512)}[mode]()
            t=perf_counter_ns();db.execute('BEGIN');writer.executemany('INSERT INTO report VALUES (?,?,?,?,?)',rows);db.execute('COMMIT');insert_ns=perf_counter_ns()-t
            db.execute('COPY (SELECT * FROM report ORDER BY ALL) TO ? (FORMAT PARQUET, COMPRESSION ZSTD)',[parquet]);db.execute('CHECKPOINT')
        with duckdb.connect(str(dest),read_only=True) as db:
            db.execute("SET threads=1; SET memory_limit='256MB'")
            actual=db.execute('SELECT * FROM report ORDER BY ALL').fetchall()
            assert actual==rows and digest(actual)==expected
            a=db.execute('DESCRIBE SELECT * FROM report').fetchall();b=db.execute('DESCRIBE SELECT * FROM read_parquet(?)',[parquet]).fetchall()
            assert [r[:2] for r in a]==[r[:2] for r in b]
            assert db.execute('SELECT * FROM read_parquet(?) ORDER BY ALL',[parquet]).fetchall()==rows
            if shape=='nested':assert expand_edges(actual)==edges and [r[0] for r in actual]==ids
        wall=perf_counter_ns()-start;cpu=process_time_ns()-cpu
        return dict(wall_ns=wall,cpu_ns=cpu,insert_ns=insert_ns,rss_peak_kib=rss(),rss_before_kib=baseline,rows=len(rows),edges=len(edges),nodes=len(ids),digest=expected,edge_digest=digest(edges),db_bytes=dest.stat().st_size,parquet_bytes=Path(parquet).stat().st_size)

def main(p):
    before=sha(p);receipt=json.loads((p.parent/'verified.json').read_text())
    assert receipt['source_id']=='mathlib-order'
    rng=random.Random(15975);records=[]
    def run(shape,mode):
        return json.loads(subprocess.check_output([sys.executable,__file__,'worker',str(p),shape,mode],text=True,timeout=30))
    for shape in SCHEMAS:
        for mode in MODES:run(shape,mode)
        for _ in range(2):
            order=list(MODES);rng.shuffle(order)
            for seq in (order,order[::-1]):
                results={m:run(shape,m) for m in seq}
                assert len({v['digest'] for v in results.values()})==1
                records.append(dict(shape=shape,order=seq,results=results))
                print(shape,{m:round(v['wall_ns']/1e6,2) for m,v in results.items()},flush=True)
    assert before==sha(p)
    assert len({v['edge_digest'] for r in records for v in r['results'].values()})==1
    out=dict(duckdb=duckdb.__version__,python=sys.version.split()[0],source_id=receipt['source_id'],artifact_identity=receipt['artifact_identity'],index_sha256=before,source_unchanged=True,records=records)
    Path('knowledge_transport_result.json').write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
    for shape in SCHEMAS:
        for mode in MODES:
            vals=[r['results'][mode] for r in records if r['shape']==shape]
            print(shape,mode,{k:round(median(v[k] for v in vals)/(1e6 if k.endswith('_ns') else 1024 if k.endswith('_kib') else 1),3) for k in ('wall_ns','cpu_ns','insert_ns','rss_peak_kib','rss_before_kib','rows','edges','nodes')})
if __name__=='__main__':
    if sys.argv[1]=='worker':print(json.dumps(worker(Path(sys.argv[2]).resolve(),sys.argv[3],sys.argv[4])))
    else:main(Path(sys.argv[1]).resolve())
