import unittest
from cache import ReachCache

class CacheTests(unittest.TestCase):
    def make(self,cap=4,mode='selective',integrity=True):
        return ReachCache({'a':{'b'},'b':set(),'c':{'d'},'d':set()},cap,mode,integrity)
    def test_selective_addition(self):
        c=self.make()
        self.assertEqual(c.query('a'),frozenset('ab'))
        c.query('c')
        c.replace('b',{'d'})
        self.assertEqual(c.query('a'),frozenset('abd'))
        self.assertEqual(c.query('c'),frozenset('cd'))
        self.assertEqual(c.stats['hits'],1)
        self.assertEqual(c.stats['invalidated'],1)
    def test_deletion_and_blocked_node(self):
        c=self.make()
        c.query('a',{'b'})
        c.replace('b',{'d'})
        self.assertEqual(c.query('a',{'b'}),frozenset('a'))
        self.assertEqual(c.stats['hits'],1)
        c.query('a')
        c.replace('a',set())
        self.assertEqual(c.query('a'),frozenset('a'))
    def test_cycle(self):
        c=self.make()
        c.replace('b',{'a'})
        self.assertEqual(c.query('a'),frozenset('ab'))
        c.replace('b',{'c'})
        self.assertEqual(c.query('a'),frozenset('abcd'))
    def test_lru(self):
        c=self.make(2)
        c.query('a');c.query('b');c.query('a');c.query('c')
        self.assertEqual(c.keys(),(('a',frozenset()),('c',frozenset())))
        self.assertEqual(c.stats['evicted'],1)
    def test_corruption(self):
        c=self.make()
        c.query('a')
        c.inject('a',set(),'payload')
        self.assertEqual(c.query('a'),frozenset('ab'))
        self.assertEqual(c.stats['corrupt'],1)
    def test_corrupt_dependency_metadata(self):
        c=self.make()
        c.query('a');c.query('c')
        c.inject('a',set(),'dependency')
        c.replace('b',{'d'})
        self.assertEqual(c.query('a'),frozenset('abd'))
        self.assertEqual(c.stats['corrupt'],1)
    def test_full_invalidation(self):
        c=self.make(mode='global')
        c.query('a');c.query('c');c.replace('b',{'d'})
        self.assertEqual(c.keys(),())
    def test_zero_and_noop(self):
        c=self.make(0)
        self.assertEqual(c.query('a'),frozenset('ab'))
        self.assertEqual(c.keys(),())
        c=self.make();c.query('a');c.replace('a',{'b'});c.query('a')
        self.assertEqual(c.stats['hits'],1)
    def test_boundary_and_ownership(self):
        g={'a':{'b'},'b':set()}
        c=ReachCache(g,2)
        g['a'].clear()
        self.assertEqual(c.query('a'),frozenset('ab'))
        with self.assertRaises(ValueError):c.replace('a',{'unknown'})
        with self.assertRaises(ValueError):c.query('unknown')
        with self.assertRaises(ValueError):c.query('a',{'a'})
        self.assertEqual(c.query('a'),frozenset('ab'))

class FaultControls(unittest.TestCase):
    def test_all_entry_fields(self):
        for field in ('payload','dependency','revision','digest'):
            with self.subTest(field=field):
                c=ReachCache({'a':{'b'},'b':set()},2)
                c.query('a')
                c.inject('a',(),field)
                self.assertEqual(c.query('a'),frozenset('ab'))
                self.assertEqual(c.stats['corrupt'],1)

    def test_unchecked_stale_metadata_negative_control(self):
        c=ReachCache({'a':{'b'},'b':set(),'c':set()},2,integrity=False)
        c.query('a')
        c.inject('a',(),'dependency')
        c.replace('b',{'c'})
        self.assertEqual(c.query('a'),frozenset('ab'))
        self.assertNotEqual(c.query('a'),frozenset('abc'))

if __name__=='__main__':unittest.main()
