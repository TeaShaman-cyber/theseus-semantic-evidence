import tempfile
import unittest
from pathlib import Path
try:
    import duckdb
except ImportError:
    duckdb=None
if duckdb is not None:
    from warehouse_batch import audit
from firmware_corpus_audit import warehouse

@unittest.skipIf(duckdb is None,"DuckDB available in warehouse venv")
class WarehouseBatchTests(unittest.TestCase):
    def test_exact_audit_equivalence(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            for path,tables in (
                ('r17/firmware.duckdb',('instructions','pcode_ops','edges')),
                ('r17-graph/graph.duckdb',('graph_nodes','graph_roots')),
                ('r17-transfer/transfer.duckdb',('transfer_scenarios','transfer_states','transfer_memory','transfer_boundaries'))):
                p=root/path;p.parent.mkdir()
                with duckdb.connect(str(p)) as c:
                    for t in tables:c.execute('create table '+t+' as select i from range(3) t(i)')
            with duckdb.connect(str(root/'r17-graph/graph.duckdb')) as c:
                c.execute("create table graph_edges as select * from (values ('a','known'),('a','known'),('b','unknown')) t(kind,status)")
                c.execute("create table graph_membership as select * from (values (1,1),(1,1),(2,1),(2,2)) t(root,pc)")
            self.assertEqual(audit(root),warehouse(root))
    def test_empty_shared_members(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            for path,tables in (
                ('r17/firmware.duckdb',('instructions','pcode_ops','edges')),
                ('r17-graph/graph.duckdb',('graph_nodes','graph_roots')),
                ('r17-transfer/transfer.duckdb',('transfer_scenarios','transfer_states','transfer_memory','transfer_boundaries'))):
                p=root/path;p.parent.mkdir()
                with duckdb.connect(str(p)) as c:
                    for t in tables:c.execute('create table '+t+'(i integer)')
            with duckdb.connect(str(root/'r17-graph/graph.duckdb')) as c:
                c.execute('create table graph_edges(kind varchar,status varchar)')
                c.execute('create table graph_membership(root integer,pc integer)')
            self.assertEqual(audit(root),warehouse(root))
if __name__=='__main__':unittest.main()
