"""Research-only verification adapters preserving the archived report contract."""
import hashlib,json,re
from stream_transport import fetch_rows


def ident(table):
    if not re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]*',table):raise ValueError('unsupported table name')
    return '"'+table+'"'


def legacy_digest(db,table):
    rows=db.execute(f'SELECT * FROM {ident(table)} ORDER BY ALL').fetchall()
    return len(rows),hashlib.sha256(json.dumps(rows,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def stream_digest(db,table,batch=256):
    h=hashlib.sha256(b'[');n=0
    for row in fetch_rows(db.execute(f'SELECT * FROM {ident(table)} ORDER BY ALL'),batch):
        if n:h.update(b',')
        h.update(json.dumps(row,sort_keys=True,separators=(',',':')).encode());n+=1
    h.update(b']');return n,h.hexdigest()


def check_schema(db,table,p):
    a=db.execute(f'DESCRIBE SELECT * FROM {ident(table)}').fetchall()
    b=db.execute('DESCRIBE SELECT * FROM read_parquet(?)',[str(p)]).fetchall()
    if [r[:2] for r in a]!=[r[:2] for r in b]:raise ValueError('schema mismatch')


def exact_counts(db,table,p,combined=False):
    t=ident(table)
    if combined:
        return db.execute(f'WITH p AS MATERIALIZED (SELECT * FROM read_parquet(?)) SELECT (SELECT count(*) FROM (SELECT * FROM {t} EXCEPT ALL SELECT * FROM p)), (SELECT count(*) FROM (SELECT * FROM p EXCEPT ALL SELECT * FROM {t}))',[str(p)]).fetchone()
    return tuple(db.execute(f'SELECT count(*) FROM (SELECT * FROM {left} EXCEPT ALL SELECT * FROM {right})',[str(p)]).fetchone()[0] for left,right in ((t,'read_parquet(?)'),('read_parquet(?)',t)))
