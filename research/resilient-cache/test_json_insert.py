import unittest
try:
    import duckdb
except ImportError:
    duckdb=None
if duckdb is not None:
    from json_insert import JsonInsert

# Reuse the exact transport contract tests without changing frozen prior tests.
@unittest.skipIf(duckdb is None,'DuckDB available in warehouse venv')
class JsonTests(unittest.TestCase):
    def test_exact_typed_rows(self):
        with duckdb.connect() as db:
            for n in ('a','b'):
                db.execute('create table '+n+' (id UBIGINT, m MAP(UBIGINT,UTINYINT), tags VARCHAR[], x UBIGINT)')
            rows=[(i,{} if i%2 else {2**64-1:255},[] if i%3 else ['a','日本語','\n"'],None if i%5 else 2**64-1) for i in range(259)]
            rows.extend([(2**64-1,None,None,0),(0,{},[],None),(0,{},[],None)])
            db.executemany('INSERT INTO a VALUES (?,?,?,?)',rows)
            JsonInsert(db,chunk=128).executemany('INSERT INTO b VALUES (?,?,?,?)',rows)
            self.assertEqual(db.execute('select * from a order by all').fetchall(),db.execute('select * from b order by all').fetchall())
    def test_rollback_and_invalid_value(self):
        with duckdb.connect() as db:
            db.execute('create table a (id INTEGER PRIMARY KEY,m MAP(UBIGINT,UTINYINT))')
            for rows in ([(1,{}),(1,{})],[(1,{}),(2,{1:256})]):
                db.execute('begin')
                with self.assertRaises(duckdb.Error):
                    JsonInsert(db,chunk=1).executemany('INSERT INTO a VALUES (?,?)',rows)
                db.execute('rollback')
                self.assertEqual(db.execute('select count(*) from a').fetchone()[0],0)
    def test_shape_and_empty(self):
        with duckdb.connect() as db:
            db.execute('create table a (id INTEGER, label VARCHAR)')
            w=JsonInsert(db,chunk=1)
            w.executemany('INSERT INTO a VALUES (?,?)',[])
            for q,rows in [('INSERT INTO a VALUES (?,?)',[(1,'ok'),(2,)]),('INSERT INTO a VALUES (?)',[(1,)]),('DELETE FROM a',[(1,'a')])]:
                with self.assertRaises(ValueError):w.executemany(q,rows)
            self.assertEqual(db.execute('select count(*) from a').fetchone()[0],0)
if __name__=='__main__':unittest.main()
