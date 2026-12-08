import unittest
try:
    import duckdb
except ImportError:
    duckdb=None
if duckdb is not None:
    from strict_json import StrictJsonInsert

@unittest.skipIf(duckdb is None,'DuckDB warehouse venv required')
class StrictTests(unittest.TestCase):
    def test_reject_coercion_before_any_insert(self):
        with duckdb.connect() as c:
            c.execute('create table t (i INTEGER,u UBIGINT,s VARCHAR,l VARCHAR[],m MAP(UBIGINT,UTINYINT))')
            ok=(1,2,'a',[],{})
            bad=[(1.5,2,'a',[],{}),(True,2,'a',[],{}),(1,'2','a',[],{}),(1,-1,'a',[],{}),
                 (2**31,2,'a',[],{}),(1,2**64,'a',[],{}),(1,2,7,[],{}),(1,2,'a',[2],{}),
                 (1,2,'a',[],{'1':2}),(1,2,'a',[],{True:2}),(1,2,'a',[],{1:True}),
                 (1,2,'a',[],{1:256}),(1,2,'a',[],{-1:1})]
            writer=StrictJsonInsert(c,chunk=1)
            for row in bad:
                with self.assertRaises(ValueError):writer.executemany('INSERT INTO t VALUES (?,?,?,?,?)',[ok,row])
                self.assertEqual(c.execute('select count(*) from t').fetchone()[0],0)
    def test_exact_boundaries(self):
        with duckdb.connect() as c:
            for n in ('a','b'):
                c.execute('create table '+n+' (i INTEGER,u UBIGINT,s VARCHAR,l VARCHAR[],m MAP(UBIGINT,UTINYINT))')
            rows=[(-2**31,2**64-1,'日本語\n"', ['a',None], {2**64-1:255,0:None}), (2**31-1,0,'',[],{}),
                  (None,None,None,None,None)]
            c.executemany('INSERT INTO a VALUES (?,?,?,?,?)',rows)
            StrictJsonInsert(c,chunk=1).executemany('INSERT INTO b VALUES (?,?,?,?,?)',rows)
            self.assertEqual(c.execute('select * from a order by all').fetchall(),c.execute('select * from b order by all').fetchall())
    def test_schema_and_rollback(self):
        with duckdb.connect() as c:
            c.execute('create table t (i INTEGER PRIMARY KEY)')
            w=StrictJsonInsert(c,chunk=1)
            c.execute('begin')
            with self.assertRaises(duckdb.Error):w.executemany('INSERT INTO t VALUES (?)',[(1,),(1,)])
            c.execute('rollback')
            self.assertEqual(c.execute('select count(*) from t').fetchone()[0],0)
            c.execute('create table other(x DOUBLE)')
            with self.assertRaises(ValueError):w.executemany('INSERT INTO other VALUES (?)',[(1.0,)])
if __name__=='__main__':unittest.main()
