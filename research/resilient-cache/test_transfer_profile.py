import unittest
try:
    import duckdb
except ImportError:
    duckdb=None
if duckdb is not None:
    from transfer_profile import InsertBatch

@unittest.skipIf(duckdb is None,'DuckDB available in warehouse venv')
class InsertBatchTests(unittest.TestCase):
    def test_typed_payload_and_chunk_boundary(self):
        with duckdb.connect() as db:
            schema='(id integer, metadata map(ubigint,utinyint), tags varchar[], x ubigint)'
            for n in ('a','b'):db.execute('create table '+n+schema)
            rows=[(i,{1:i%256} if i%2 else {},['a','b'] if i%3 else [],None if i%5 else i) for i in range(259)]
            db.executemany('INSERT INTO a VALUES (?,?,?,?)',rows)
            InsertBatch(db).executemany('INSERT INTO b VALUES (?,?,?,?)',rows)
            self.assertEqual(db.execute('select * from a order by all').fetchall(),db.execute('select * from b order by all').fetchall())
    def test_transaction_rollback(self):
        with duckdb.connect() as db:
            db.execute('create table a (id integer primary key)')
            db.execute('begin')
            with self.assertRaises(duckdb.ConstraintException):
                InsertBatch(db,chunk=2).executemany('INSERT INTO a VALUES (?)',[(1,),(2,),(2,)])
            db.execute('rollback')
            self.assertEqual(db.execute('select count(*) from a').fetchone()[0],0)
if __name__=='__main__':unittest.main()
