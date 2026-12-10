"""Read-only ordered graph traversal and exact streaming verification."""
import hashlib,json
from itertools import zip_longest

EDGE_SQL='SELECT source_id,target_id,relation,evidence_grade,producer FROM edges ORDER BY 1,2,3,4,5'

def source_rows(db,shape,max_degree=512):
    if shape not in ('flat','nested') or type(max_degree) is not int or max_degree<1:
        raise ValueError('unsupported shape or degree cap')
    edges=iter(db.execute(EDGE_SQL));edge=next(edges,None);previous=None
    for (node,) in db.execute('SELECT id FROM nodes ORDER BY id'):
        if type(node) is not str or (previous is not None and node<=previous):
            raise ValueError('invalid node order or identity')
        previous=node
        if edge is not None and (type(edge[0]) is not str or edge[0]<node):
            raise ValueError('orphan source')
        cols=[[],[],[],[]]
        while edge is not None and edge[0]==node:
            if shape=='flat':yield edge
            else:
                if len(cols[0])>=max_degree:raise ValueError('degree cap exceeded')
                for col,v in zip(cols,edge[1:]):col.append(v)
            edge=next(edges,None)
        if shape=='nested':yield (node,*cols)
    if edge is not None:raise ValueError('orphan source')

class RowDigest:
    def __init__(self):self.h=hashlib.sha256(b'[');self.count=0
    def add(self,row):
        if self.count:self.h.update(b',')
        self.h.update(json.dumps(row,ensure_ascii=True,separators=(',',':'),allow_nan=False).encode('ascii'));self.count+=1
    def receipt(self):
        h=self.h.copy();h.update(b']');return self.count,h.hexdigest()

def scan(rows):
    d=RowDigest()
    for row in rows:d.add(row)
    return d.receipt()

def verify(expected,actual):
    d=RowDigest();missing=object()
    for a,b in zip_longest(expected,actual,fillvalue=missing):
        if a is missing or b is missing or a!=b:raise ValueError('row mismatch at '+str(d.count))
        d.add(b)
    return d.receipt()

def fetch_rows(cursor,batch=256):
    if type(batch) is not int or batch<1:raise ValueError('invalid fetch batch')
    while True:
        rows=cursor.fetchmany(batch)
        if not rows:return
        yield from rows
