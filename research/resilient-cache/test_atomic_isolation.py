import tempfile,unittest
from pathlib import Path
import duckdb
from atomic_transport import write_atomic

class IsolationTests(unittest.TestCase):
    def test_other_reader_only_sees_committed_rows(self):
        with tempfile.TemporaryDirectory() as d:
            p=str(Path(d)/'isolation.duckdb')
            with duckdb.connect(p) as writer,duckdb.connect(p) as reader:
                writer.execute("create table report(a varchar); insert into report values ('prior')")
                def rows():
                    for _ in range(4):yield ('x'*40,)
                    self.assertGreater(writer.execute('select count(*) from report').fetchone()[0],1)
                    self.assertEqual(reader.execute('select * from report').fetchall(),[('prior',)])
                    yield ('last',)
                write_atomic(writer,rows(),('a',),('VARCHAR',),96)
                self.assertEqual(reader.execute('select count(*) from report').fetchone()[0],6)
