import unittest
from random import Random
from regime import Sensor
from window import Window,decision

class WindowTests(unittest.TestCase):
    def test_exact_against_recomputation(self):
        rng=Random(76);w=Window(32);history=[]
        for i in range(512):
            gap=rng.randrange(5)
            for _ in range(gap):w.edit()
            u=str(rng.randrange(20));d=frozenset(str(rng.randrange(20)) for _ in range(rng.randrange(3)))
            size=rng.randrange(100);w.query(u,d,size);history.append((u,d,size,gap))
            if i<31:self.assertIsNone(w.key());continue
            s=Sensor(32)
            for j,(u,d,size,gap) in enumerate(history[-32:]):
                for _ in range(gap if j else 0):s.observe('edit','x',frozenset())
                s.observe('query',u,d)
            self.assertEqual(w.key(),s.key())
            self.assertEqual(w.result_sum,sum(x[2] for x in history[-32:]))
            self.assertLessEqual(len(w.keys),32)
    def test_repeated_eviction(self):
        w=Window(4)
        for i in range(20):w.query('a',frozenset(),5)
        self.assertEqual(w.key(),(0,0,0))
        for i in range(4):w.query(str(i),frozenset('x'),1)
        self.assertEqual(w.key(),(2,2,0))
        self.assertEqual(w.result_sum,4)
        self.assertEqual(len(w.keys),4)
    def test_guard_does_not_invent_competence(self):
        self.assertEqual(decision('UNKNOWN','journal',100,20),'journal')
        self.assertEqual(decision('CANDIDATE','direct',20,20),'direct')
        self.assertEqual(decision('CANDIDATE','direct',21,20),'journal')
        self.assertEqual(decision('CANDIDATE','direct',21,None),'direct')
if __name__=='__main__':unittest.main()
