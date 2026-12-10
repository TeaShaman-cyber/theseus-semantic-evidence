import tempfile,unittest
from pathlib import Path
import duckdb
from report_verification import legacy_digest,stream_digest,exact_counts,check_schema

class ReportTests(unittest.TestCase):
    def test_digest_typed_rows_and_empty(self):
        with duckdb.connect() as db:
            db.execute('create table report(i INTEGER,u UBIGINT,s VARCHAR,l VARCHAR[],m MAP(UBIGINT,UTINYINT))')
            self.assertEqual(legacy_digest(db,'report'),stream_digest(db,'report',1))
            rows=[(-2**31,2**64-1,'日本語\n"',['a',None],{2**64-1:255,0:None}), (2**31-1,0,'',[],{}),(None,None,None,None,None)]
            db.executemany('insert into report values (?,?,?,?,?)',rows+rows[:1])
            for batch in (1,2,256):self.assertEqual(stream_digest(db,'report',batch),legacy_digest(db,'report'))
    def test_bidirectional_multiplicity_and_null(self):
        with tempfile.TemporaryDirectory() as d,duckdb.connect() as db:
            p=str(Path(d)/'data.parquet')
            db.execute('create table report(s VARCHAR,m MAP(UBIGINT,UTINYINT)); create table other as select * from report')
            rows=[('a',{1:0}),('a',{1:0}),(None,None)]
            db.executemany('insert into report values (?,?)',rows)
            db.executemany('insert into other values (?,?)',rows[1:]+[('b',{})])
            db.execute('copy other to ? (format parquet)',[p]);check_schema(db,'report',p)
            for combined in (False,True):self.assertEqual(exact_counts(db,'report',p,combined),(1,1))
            db.execute('delete from other');db.executemany('insert into other values (?,?)',rows);db.execute('copy other to ? (format parquet, overwrite true)',[p]);self.assertEqual(exact_counts(db,'report',p,True),(0,0))
    def test_schema_mismatch(self):
        with tempfile.TemporaryDirectory() as d,duckdb.connect() as db:
            p=str(Path(d)/'data.parquet');db.execute('create table report(a INTEGER); create table other(a BIGINT)');db.execute('copy other to ? (format parquet)',[p])
            with self.assertRaises(ValueError):check_schema(db,'report',p)
