import unittest
from ablation import EagerPacked, RevisionPacked

class AblationTests(unittest.TestCase):
    def make(self,cls):
        return cls({'a':{'b'},'b':set(),'c':{'d'},'d':set()},4,32,'sha',{'a','c','d'})
    def test_exact_freshness(self):
        for cls in (EagerPacked,RevisionPacked):
            c=self.make(cls)
            self.assertEqual(c.query('a'),frozenset('a'))
            c.query('c')
            c.replace('b',{'d'})
            self.assertEqual(c.query('a'),frozenset('ad'))
            self.assertEqual(c.query('c'),frozenset('cd'))
            self.assertEqual(c.stats['hits'],1)
    def test_no_rollover(self):
        c=self.make(RevisionPacked);c.query('a')
        for _ in range(100):
            c.replace('c',set());c.replace('c',{'d'})
        self.assertEqual(c.query('a'),frozenset('a'))
        self.assertEqual(c.stats['hits'],1)
        c.replace('b',{'d'})
        self.assertEqual(c.query('a'),frozenset('ad'))
    def test_fault_before_edit(self):
        for cls in (EagerPacked,RevisionPacked):
            c=self.make(cls);c.query('a')
            c.inject('a',(),'dependency')
            c.replace('b',{'d'})
            self.assertEqual(c.query('a'),frozenset('ad'))
            self.assertEqual(c.stats['corrupt'],1)
    def test_revision_table_fault(self):
        c=self.make(RevisionPacked);c.query('a');c.replace('b',{'d'})
        c.inject_table()
        self.assertEqual(c.query('a'),frozenset('ad'))
        self.assertEqual(c.stats['table_corrupt'],1)
        c.replace('b',set())
        self.assertEqual(c.query('a'),frozenset('a'))
    def test_delete_scope(self):
        for cls in (EagerPacked,RevisionPacked):
            c=self.make(cls);c.query('a',{'b'})
            c.replace('b',{'d'})
            self.assertEqual(c.query('a',{'b'}),frozenset('a'))
            self.assertEqual(c.stats['hits'],1)
    def test_lru(self):
        for cls in (EagerPacked,RevisionPacked):
            c=cls({'a':{'b'},'b':set()},1)
            c.query('a');c.query('b')
            self.assertEqual(c.stats['evicted'],1)
if __name__=='__main__':unittest.main()
