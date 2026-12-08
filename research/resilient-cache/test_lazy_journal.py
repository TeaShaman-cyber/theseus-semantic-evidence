import unittest
from itertools import product
from lazy_journal import LazyJournal
from experiment import expected

class LazyTests(unittest.TestCase):
    def make(self,**kw):
        return LazyJournal({'a':{'b'},'b':set(),'c':set()},2,2,'sha',**kw)
    def test_idle_activation(self):
        c=self.make(ghost=2)
        old=c.journal
        c.replace('b',{'c'})
        self.assertEqual(c.journal,old)
        self.assertEqual(c.query('a'),frozenset('abc'))
        self.assertFalse(c.cache)
        c.query('a')
        self.assertEqual(c.journal,c.revision.to_bytes(8,'little'))
        c.replace('b',set())
        self.assertEqual(c.query('a'),frozenset('ab'))
    def test_corrupt_miss_then_hit(self):
        c=self.make(hit_only=True)
        c.query('a');c.replace('b',{'c'});c.inject_journal()
        self.assertEqual(c.query('c'),frozenset('c'))
        self.assertEqual(c.stats['journal_corrupt'],0)
        self.assertEqual(c.query('a'),frozenset('abc'))
        self.assertEqual(c.stats['journal_corrupt'],1)
    def test_old_valid_history(self):
        c=self.make(hit_only=True)
        c.query('a');old=c.journal,c.journal_digest
        c.replace('b',{'c'});c.journal,c.journal_digest=old
        self.assertEqual(c.query('a'),frozenset('abc'))
        self.assertEqual(c.stats['journal_corrupt'],1)
    def test_exhaustive(self):
        g={'a':{'b'},'b':set(),'c':set()}
        actions=[('query','a',frozenset()),('query','c',frozenset()),('edit','b',frozenset('c')),('edit','b',frozenset())]
        for ops in product(actions,repeat=5):
            want=expected(g,set(g),ops)
            for ghost,hit_only in product((0,2),(False,True)):
                c=LazyJournal(g,1,1,'sha',ghost=ghost,hit_only=hit_only)
                for (k,u,d),a in zip(ops,want):
                    if k=='edit':c.replace(u,d)
                    else:self.assertEqual(c.query(u,d),a)
                    self.assertLessEqual(len(c.cache),1)
                    self.assertLessEqual(len(c.ghost),ghost)
    def test_payload_fault(self):
        c=self.make(hit_only=True)
        c.query('a');c.inject('a',(),'dependency')
        self.assertEqual(c.query('a'),frozenset('ab'))
        self.assertEqual(c.stats['corrupt'],1)
if __name__=='__main__':unittest.main()
