"""Read-only aggregate inventory: one connection and one snapshot per database."""
from contextlib import contextmanager
import duckdb

@contextmanager
def connection(path):
    c=duckdb.connect(str(path),read_only=True)
    try:
        c.execute('begin transaction')
        yield c
        c.execute('commit')
    finally:
        c.close()

def rows(c,q):
    cursor=c.execute(q)
    names=[d[0] for d in cursor.description]
    return [dict(zip(names,row)) for row in cursor.fetchall()]

def counts(c,tables):
    q=' union all '.join("select '"+t+"' as relation,count(*) as n from "+t for t in tables)
    return {r['relation']:r['n'] for r in rows(c,q)}

def audit(root):
    r={}
    for path,tables in (
        ('r17/firmware.duckdb',('instructions','pcode_ops','edges')),
        ('r17-graph/graph.duckdb',('graph_nodes','graph_edges','graph_roots')),
        ('r17-transfer/transfer.duckdb',('transfer_scenarios','transfer_states','transfer_memory','transfer_boundaries'))):
        with connection(root/path) as c:
            r.update(counts(c,tables))
            if path=='r17-graph/graph.duckdb':
                r['edge_classes']=rows(c,'select kind,status,count(*) as n from graph_edges group by kind,status order by kind,status')
                r['membership']=rows(c,'select count(*) as memberships,count(distinct (root,pc)) as distinct_pairs,count(distinct pc) as distinct_members,count(distinct root) as roots from graph_membership')[0]
                r['shared']=rows(c,'select count(*) as shared_nodes,cast(sum(n) as varchar) as shared_memberships from (select pc,count(distinct root) as n from graph_membership group by pc having n>1)')[0]
    return r
