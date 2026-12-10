import tempfile,unittest
from pathlib import Path
import duckdb
from native_transport import write_native, bounded_payloads, write_bounded

class NativeTests(unittest.TestCase):
    def test_exact_csv_and_json(self):
        rows=[('',None),('NULL','x\n"y'),('я,\r\n','a\x00b'),('NULL','x\n"y')]
        for mode in ('csv','ndjson'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as d, duckdb.connect() as db:
                db.execute('create table report(a varchar,b varchar)')
                write_native(db,rows,('a','b'),('VARCHAR','VARCHAR'),mode,Path(d))
                self.assertEqual(db.execute('select * from report').fetchall(),rows)
                self.assertEqual(list(Path(d).iterdir()),[])
    def test_nested_and_invalid(self):
        rows=[('a',[]),('b',[None,'','日本']),('c',None)]
        with tempfile.TemporaryDirectory() as d,duckdb.connect() as db:
            db.execute('create table report(a varchar,b varchar[])')
            with self.assertRaises(ValueError):write_native(db,[('x',[1])],('a','b'),('VARCHAR','VARCHAR[]'),'ndjson',Path(d))
            with self.assertRaises(ValueError):write_native(db,rows,('a','b'),('VARCHAR','VARCHAR[]'),'csv',Path(d))
            self.assertEqual(db.execute('select count(*) from report').fetchone()[0],0)
            write_native(db,rows,('a','b'),('VARCHAR','VARCHAR[]'),'ndjson',Path(d))
            self.assertEqual(db.execute('select * from report').fetchall(),rows)
    def test_byte_budget_and_reject_before_insert(self):
        rows=[('я'*8,),('x'*10,),('z'*20,)]
        payloads=list(bounded_payloads(rows,('a',),('VARCHAR',),96))
        import json
        self.assertTrue(all(len(p.encode('ascii'))<=96 for p in payloads))
        self.assertEqual([x['a'] for p in payloads for x in json.loads(p)],[r[0] for r in rows])
        with duckdb.connect() as db:
            db.execute('create table report(a varchar)')
            with self.assertRaises(ValueError):write_bounded(db,[('ok',),('x'*200,)],('a',),('VARCHAR',),96)
            self.assertEqual(db.execute('select count(*) from report').fetchone()[0],0)
            write_bounded(db,rows,('a',),('VARCHAR',),96)
            self.assertEqual(db.execute('select * from report').fetchall(),rows)
    def test_file_budget_and_cleanup(self):
        with tempfile.TemporaryDirectory() as d,duckdb.connect() as db:
            db.execute('create table report(a varchar)')
            with self.assertRaises(ValueError):write_native(db,[('abc',),('x'*100,)],('a',),('VARCHAR',),'ndjson',Path(d),file_cap=32)
            self.assertEqual(db.execute('select count(*) from report').fetchone()[0],0)
            self.assertEqual(list(Path(d).iterdir()),[])
