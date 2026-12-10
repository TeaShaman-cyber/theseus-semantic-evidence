import tempfile,unittest
from pathlib import Path
import duckdb
from atomic_transport import write_atomic
from native_transport import write_bounded

class AtomicTests(unittest.TestCase):
    def test_stream_and_equivalent_payload(self):
        rows=[('a'*20,),('я'*8,),('',),(None,),('a'*20,)]
        with duckdb.connect() as db:
            db.execute('create table report(a varchar)')
            db.execute('begin');expected=write_bounded(db,rows,('a',),('VARCHAR',),96);db.execute('rollback')
            actual=write_atomic(db,iter(rows),('a',),('VARCHAR',),96)
            self.assertEqual(expected,actual)
            self.assertEqual(db.execute('select * from report').fetchall(),rows)
    def test_late_errors_rollback_and_reopen(self):
        for bad in ((123,),('x'*200,),('too','many')):
            with self.subTest(bad=bad),tempfile.TemporaryDirectory() as d:
                p=str(Path(d)/'data.duckdb')
                with duckdb.connect(p) as db:
                    db.execute("create table report(a varchar); insert into report values ('existing')")
                    def rows():
                        for _ in range(4):yield ('a'*40,)
                        self.assertGreater(db.execute('select count(*) from report').fetchone()[0],1)
                        yield bad
                    with self.assertRaises(ValueError):write_atomic(db,rows(),('a',),('VARCHAR',),96)
                    self.assertEqual(db.execute('select * from report').fetchall(),[('existing',)])
                with duckdb.connect(p,read_only=True) as db:
                    self.assertEqual(db.execute('select * from report').fetchall(),[('existing',)])
    def test_database_constraint_and_iterator_failure(self):
        with duckdb.connect() as db:
            db.execute('create table report(a varchar primary key)')
            with self.assertRaises(duckdb.ConstraintException):write_atomic(db,iter([('x'*40,),('y'*40,),('x'*40,)]),('a',),('VARCHAR',),96)
            self.assertEqual(db.execute('select count(*) from report').fetchone()[0],0)
            def rows():
                yield ('x'*40,);yield ('y'*40,);raise RuntimeError('source failure')
            with self.assertRaises(RuntimeError):write_atomic(db,rows(),('a',),('VARCHAR',),96)
            self.assertEqual(db.execute('select count(*) from report').fetchone()[0],0)
    def test_existing_transaction_not_taken_over(self):
        with duckdb.connect() as db:
            db.execute('create table report(a varchar)');db.execute('begin');db.execute("insert into report values ('prior')")
            with self.assertRaises(duckdb.TransactionException):write_atomic(db,[('x',)],('a',),('VARCHAR',),96)
            db.execute('rollback')
            self.assertEqual(db.execute('select count(*) from report').fetchone()[0],0)
    def test_schema_mismatch_and_empty(self):
        with duckdb.connect() as db:
            db.execute('create table report(a varchar,b varchar)')
            with self.assertRaises(ValueError):write_atomic(db,[],('b','a'),('VARCHAR','VARCHAR'),96)
            self.assertEqual(write_atomic(db,iter(()),('a','b'),('VARCHAR','VARCHAR'),96),dict(payload_bytes=0,max_payload_bytes=0,statements=0))
