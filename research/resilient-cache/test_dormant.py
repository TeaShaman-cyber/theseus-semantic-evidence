import unittest
from itertools import product
from dormant import Dormant, FingerprintAdmission
from experiment import expected
from random import Random

class DormantTests(unittest.TestCase):
    def make(self,cls=Dormant,**kw):
        return cls({'a':{'b'},'b':set(),'c':set()},2,2,**kw)
    def test_idle_edit_then_activation(self):
        c=self.make()
        old=c.history
        for i in range(10):c.replace('b',{'c'} if i%2==0 else set())
        self.assertEqual(c.history,old)
        self.assertEqual(c.revision,10)
        self.assertEqual(c.query('a'),frozenset('ab'))
        self.assertFalse(c.cache)
        c.replace('b',{'c'})
        self.assertEqual(c.query('a'),frozenset('abc'))
        self.assertEqual(c.floor,c.revision)
        self.assertEqual(c.stats['dormant_edits'],11)
        c.replace('b',set())
        self.assertEqual(c.query('a'),frozenset('ab'))
    def test_fault_idle_and_active(self):
        c=self.make(threshold=1)
        c.history=b'broken'
        self.assertEqual(c.query('a'),frozenset('ab'))
        self.assertEqual(c.floor,c.revision)
        c.history=b'broken'
        c.replace('b',{'c'})
        self.assertEqual(c.query('a'),frozenset('abc'))
        self.assertEqual(c.stats['journal_corrupt'],1)
        c.inject('a',(),'dependency')
        self.assertEqual(c.query('a'),frozenset('abc'))
    def test_zero_capacity(self):
        c=Dormant({'a':set()},0,1)
        c.replace('a',{'a'});c.query('a')
        self.assertEqual(c.stats['dormant_edits'],1)
        self.assertFalse(c.cache);self.assertFalse(c.ghost)
    def test_fingerprint_collision_is_economic_only(self):
        c=FingerprintAdmission({'a':{'b'},'b':set()},1,1,slots=1,bits=1)
        c.query('a');c.query('b')
        c.replace('a',set())
        self.assertEqual(c.query('a'),frozenset('a'))
        self.assertEqual(c.query('b'),frozenset('b'))
        self.assertLessEqual(len(c.cache),1)
    def test_oracle_exhaustive(self):
        g={'a':{'b'},'b':set(),'c':set()}
        actions=[('query','a',frozenset()),('query','c',frozenset()),
                 ('edit','b',frozenset('c')),('edit','b',frozenset())]
        for ops in product(actions,repeat=5):
            want=expected(g,set(g),ops)
            for cls in (Dormant,FingerprintAdmission):
                c=cls(g,1,1,threshold=None)
                for (k,u,d),a in zip(ops,want):
                    if k=='edit':c.replace(u,d)
                    else:self.assertEqual(c.query(u,d),a)
                    self.assertLessEqual(len(c.cache),1)
    def test_memory_bound(self):
        c=FingerprintAdmission({str(i):set() for i in range(300)},4,2,slots=16)
        for i in range(300):c.query(str(i))
        self.assertEqual(len(c.tags),16)
        self.assertEqual(c.tags.itemsize*len(c.tags),128)
        self.assertFalse(c.ghost)
if __name__=='__main__':unittest.main()
