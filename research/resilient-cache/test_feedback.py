import unittest
from feedback import Loop, Observation

class LoopTests(unittest.TestCase):
    def obs(self,i,a='journal',cost=100,hits=80):
        return Observation(i,a,cost,100,hits)
    def test_drift_needs_two_observations(self):
        l=Loop('journal',period=100)
        self.assertFalse(l.observe(self.obs(0)))
        self.assertFalse(l.observe(self.obs(1)))
        self.assertFalse(l.observe(self.obs(2,hits=0)))
        self.assertTrue(l.observe(self.obs(3,hits=0)))
    def test_two_independent_probes_before_switch(self):
        l=Loop('journal',period=2)
        l.observe(self.obs(0));self.assertTrue(l.observe(self.obs(1)))
        l.review({'direct':40,'journal':100,'compact':90})
        self.assertEqual(l.action,'journal')
        self.assertTrue(l.observe(self.obs(2)))
        l.review({'direct':42,'journal':100,'compact':90})
        self.assertEqual(l.action,'direct')
        self.assertEqual(l.version,2)
        self.assertEqual(len(l.reviews),2)
    def test_counterexample_retained(self):
        l=Loop('journal',period=1)
        self.assertTrue(l.observe(self.obs(0)))
        l.review({'direct':40,'journal':100,'compact':90})
        self.assertTrue(l.observe(self.obs(1)))
        l.review({'direct':90,'journal':100,'compact':40})
        self.assertEqual(l.action,'journal')
        self.assertEqual(len(l.reviews),2)
        self.assertEqual(l.reviews[0]['costs']['direct'],40)
    def test_budget_and_no_counterfactual(self):
        l=Loop('journal',period=1,budget=1)
        self.assertTrue(l.observe(self.obs(0)))
        l.review({'direct':40,'journal':100,'compact':90})
        self.assertFalse(l.observe(self.obs(1)))
        self.assertEqual(l.action,'journal')
        self.assertEqual(l.state,'BUDGET_EXHAUSTED')
    def test_reject_bad_evidence(self):
        l=Loop('journal',period=1)
        with self.assertRaises(ValueError):l.review({'direct':1,'journal':2,'compact':3})
        l.observe(self.obs(0))
        with self.assertRaises(ValueError):l.review({'direct':1,'journal':99,'compact':3})
        with self.assertRaises(ValueError):l.observe(self.obs(0))
if __name__=='__main__':unittest.main()
