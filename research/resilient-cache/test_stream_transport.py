import sqlite3,unittest
from knowledge_transport import digest,group_edges
from stream_transport import source_rows,scan,verify

class StreamTests(unittest.TestCase):
    def fixture(self):
        c=sqlite3.connect(':memory:');self.addCleanup(c.close)
        c.executescript('create table nodes(id text);create table edges(source_id text,target_id text,relation text,evidence_grade text,producer text);')
        c.executemany('insert into nodes values (?)',[('c',),('a',),('b',)])
        edges=[('a','x','r','g','p'),('a','x','r','g','p'),('c','я','r','g','p')]
        c.executemany('insert into edges values (?,?,?,?,?)',edges)
        return c,edges
    def test_exact_stream_digest_and_empty_nodes(self):
        c,edges=self.fixture()
        for shape,expected in [('flat',edges),('nested',group_edges(['a','b','c'],edges))]:
            self.assertEqual(list(source_rows(c,shape)),expected)
            self.assertEqual(scan(source_rows(c,shape)),(len(expected),digest(expected)))
            self.assertEqual(verify(source_rows(c,shape),iter(expected)),(len(expected),digest(expected)))
    def test_missing_extra_or_corrupt_row_rejected(self):
        c,edges=self.fixture()
        for bad in (edges[:-1],edges+edges[-1:],list(reversed(edges))):
            with self.assertRaises(ValueError):verify(source_rows(c,'flat'),iter(bad))
    def test_orphan_and_duplicate_nodes(self):
        c,_=self.fixture();c.execute("insert into edges values ('z','x','r','g','p')")
        for shape in ('flat','nested'):
            with self.assertRaises(ValueError):list(source_rows(c,shape))
        c.execute("delete from edges where source_id='z'");c.execute("insert into nodes values ('b')")
        with self.assertRaises(ValueError):list(source_rows(c,'nested'))
    def test_group_limit(self):
        c,_=self.fixture()
        with self.assertRaises(ValueError):list(source_rows(c,'nested',max_degree=1))
    def test_empty_digest(self):
        self.assertEqual(scan(iter(())),(0,digest([])))
