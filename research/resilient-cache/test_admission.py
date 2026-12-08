import unittest
from admission import Admission
from experiment import expected
from random import Random

class AdmissionTests(unittest.TestCase):
    def test_repeat(self):
        c=Admission({'a':{'b'},'b':set()},2,2,ghost=4,threshold=None)
        self.assertEqual(c.query('a'),frozenset('ab'))
        self.assertEqual(len(c.cache),0)
        c.query('a');self.assertEqual(len(c.cache),1)
        c.query('a');self.assertEqual(c.stats['hits'],1)
    def test_expensive(self):
        c=Admission({'a':{'b'},'b':set()},2,2,ghost=4,threshold=2)
        c.query('a');self.assertEqual(len(c.cache),1)
        c.query('b');self.assertEqual(len(c.cache),1)
    def test_edit_and_corruption(self):
        c=Admission({'a':{'b'},'b':set(),'c':set()},2,2,threshold=1)
        c.query('a')
        c.replace('b',{'c'})
        self.assertEqual(c.query('a'),frozenset('abc'))
        c.inject('a',(),'dependency')
        self.assertEqual(c.query('a'),frozenset('abc'))
        c.history=c.history[:-1]+bytes([c.history[-1]^1])
        self.assertEqual(c.query('a'),frozenset('abc'))
        self.assertEqual(c.stats['journal_corrupt'],1)
    def test_oracle_and_bounds(self):
        rng=Random(76);g={str(i):{str((i+1)%12)} for i in range(12)}
        ops=[]
        for i in range(500):
            u=str(rng.randrange(12))
            if i%3==0:ops.append(('edit',u,frozenset(str(rng.randrange(12)) for _ in range(2))))
            else:ops.append(('query',u,frozenset()))
        want=expected(g,set(g),ops)
        for t in (None,1,8):
            c=Admission(g,3,2,ghost=5,threshold=t)
            for (k,u,d),a in zip(ops,want):
                if k=='edit':c.replace(u,d)
                else:self.assertEqual(c.query(u,d),a)
                self.assertLessEqual(len(c.cache),3);self.assertLessEqual(len(c.ghost),5)
    def test_no_capacity(self):
        c=Admission({'a':set()},0,2,threshold=1)
        for _ in range(4):c.query('a')
        self.assertFalse(c.cache);self.assertFalse(c.ghost)
if __name__=='__main__':unittest.main()
