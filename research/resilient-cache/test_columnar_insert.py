import unittest
try:
    import duckdb
except ImportError:
    duckdb=None
if duckdb is not None:
    from columnar_insert import ColumnarInsert

@unittest.skipIf(duckdb is None,'DuckDB available in warehouse venv')
class ColumnarTests(unittest.TestCase):
    def test_exact_typed_rows(self):
        with duckdb.connect() as db:
            for n in ('a','b'):
                db.execute('create table '+n+' (id UBIGINT, m MAP(UBIGINT,UTINYINT), tags VARCHAR[], x UBIGINT)')
            rows=[(i,{} if i%2 else {2**64-1:255},[] if i%3 else ['a'],None if i%5 else 2**64-1) for i in range(259)]
            rows.extend([(2**64-1,None,None,0), (0,{},[],None), (0,{},[],None)])
            db.executemany('INSERT INTO a VALUES (?,?,?,?)',rows)
            ColumnarInsert(db,chunk=128).executemany('INSERT INTO b VALUES (?,?,?,?)',rows)
            self.assertEqual(db.execute('select * from a order by all').fetchall(),db.execute('select * from b order by all').fetchall())
    def test_rollback(self):
        with duckdb.connect() as db:
            db.execute('create table a (id integer primary key)')
            db.execute('begin')
            with self.assertRaises(duckdb.ConstraintException):
                ColumnarInsert(db,chunk=2).executemany('INSERT INTO a VALUES (?)',[(1,),(2,),(2,)])
            db.execute('rollback')
            self.assertEqual(db.execute('select count(*) from a').fetchone()[0],0)
    def test_shape_rejected_before_write(self):
        with duckdb.connect() as db:
            db.execute('create table a (id integer, label varchar)')
            w=ColumnarInsert(db,chunk=1)
            with self.assertRaises(ValueError):
                w.executemany('INSERT INTO a VALUES (?,?)',[(1,'ok'),(2,)])
            self.assertEqual(db.execute('select count(*) from a').fetchone()[0],0)
            with self.assertRaises(ValueError):
                w.executemany('INSERT INTO a VALUES (?)',[(1,)])
            with self.assertRaises(ValueError):
                w.executemany('DELETE FROM a',[(1,'a')])
    def test_empty_batch(self):
        with duckdb.connect() as db:
            db.execute('create table a (id integer)')
            ColumnarInsert(db).executemany('INSERT INTO a VALUES (?)',[])
            self.assertEqual(db.execute('select count(*) from a').fetchone()[0],0)
    def test_invalid_byte(self):
        with duckdb.connect() as db:
            db.execute('create table a (id integer, m MAP(UBIGINT,UTINYINT))')
            db.execute('begin')
            with self.assertRaises(duckdb.Error):
                ColumnarInsert(db,chunk=1).executemany('INSERT INTO a VALUES (?,?)',[(1,{}),(2,{1:256})])
            db.execute('rollback')
            self.assertEqual(db.execute('select count(*) from a').fetchone()[0],0)
if __name__=='__main__':unittest.main()
