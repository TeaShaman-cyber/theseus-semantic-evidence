import unittest
from random import Random
from regime import Case,Memory
from incremental import Incremental

class IncrementalTests(unittest.TestCase):
    def cases(self):
        return [
            Case(str(i),str(i//2),(i%2,0,0),
                 {'direct':10,'journal':100,'compact':90} if i%7 else
                 {'direct':100,'journal':10,'compact':90}, {})
            for i in range(24)]
    def test_every_prefix_matches_batch(self):
        rows=self.cases()
        for seed in range(5):
            Random(seed).shuffle(rows)
            x=Incremental('s')
            for i,c in enumerate(rows):
                x.add(c,'s')
                for m in ('strict','consensus'):
                    self.assertEqual(x.rules(m),Memory.fit(rows[:i+1],'s',m).rules)
    def test_duplicate_and_conflict(self):
        x=Incremental('s');c=self.cases()[0]
        self.assertTrue(x.add(c,'s'))
        self.assertFalse(x.add(c,'s'))
        with self.assertRaises(ValueError):x.add(Case(c.ident,c.seed,c.key,{'direct':1,'journal':2,'compact':3},{}),'s')
        with self.assertRaises(ValueError):x.add(self.cases()[1],'wrong')
        self.assertEqual(len(x.events),1)
    def test_roundtrip_and_negative_evidence(self):
        x=Incremental('s')
        c=Case('partial','seed',(2,1,0),{'direct':10,'journal':100},{'compact':90})
        x.add(c,'s')
        y=Incremental.loads(x.dumps(),'s')
        self.assertEqual(y.dumps(),x.dumps())
        self.assertEqual(y.rules('strict'),{})
        with self.assertRaises(ValueError):Incremental.loads(x.dumps(),'other')
    def test_bad_evidence_does_not_mutate(self):
        x=Incremental('s')
        with self.assertRaises(ValueError):x.add(Case('a','1',(0,0,0),{'direct':0,'journal':2,'compact':3},{}),'s')
        self.assertEqual(len(x.events),0)
    def test_copy_and_conflict_retracts_rule(self):
        x=Incremental('s')
        for i in range(3):x.add(Case(str(i),str(i),(0,0,0),{'direct':10,'journal':100,'compact':90},{}),'s')
        self.assertEqual(x.choose((0,0,0),'s','consensus'),('CANDIDATE','direct'))
        c=Case('bad','4',(0,0,0),{'direct':100,'journal':10,'compact':90},{})
        x.add(c,'s')
        self.assertEqual(x.choose((0,0,0),'s','consensus'),('UNKNOWN','journal'))
        c.exact['direct']=1
        self.assertEqual(x.choose((0,0,0),'s','consensus'),('UNKNOWN','journal'))
if __name__=='__main__':unittest.main()
