import unittest
from feedback import Observation
from racing import Probe,RacingLoop,run_probe

class RacingTests(unittest.TestCase):
    def loop(self):
        l=RacingLoop('journal',period=1)
        self.assertTrue(l.observe(Observation(0,'journal',100,10,9)))
        return l
    def test_censored_is_not_exact_cost(self):
        l=self.loop()
        l.review_bounded({'direct':Probe(86,False,4),'compact':Probe(70,True,10)})
        self.assertEqual(l.pending,'compact')
        self.assertNotIn('direct',l.reviews[-1]['costs'])
        self.assertFalse(l.reviews[-1]['probes']['direct']['complete'])
        self.assertEqual(l.action,'journal')
        self.assertTrue(l.observe(Observation(1,'journal',100,10,9)))
        l.review_bounded({'direct':Probe(86,False,3),'compact':Probe(70,True,10)})
        self.assertEqual(l.action,'compact')
    def test_unsafe_early_stop_rejected(self):
        l=self.loop()
        with self.assertRaises(ValueError):
            l.review_bounded({'direct':Probe(85,False,4),'compact':Probe(70,True,10)})
        self.assertTrue(l.due)
        with self.assertRaises(ValueError):
            l.review_bounded({'direct':Probe(80,True,9),'compact':Probe(70,True,10)})
    def test_never_select_incomplete(self):
        l=self.loop()
        l.review_bounded({'direct':Probe(90,False,2),'compact':Probe(86,False,5)})
        self.assertEqual(l.action,'journal')
        self.assertIsNone(l.pending)
    def test_bounded_execution(self):
        class Engine:
            def query(self,u,d):return frozenset({u})
        ops=[('query','a',frozenset())]*10
        ticks=iter(range(1000))
        result=run_probe(Engine,ops,[frozenset('a')]*10,3,clock=lambda:next(ticks))
        self.assertFalse(result.complete)
        self.assertEqual(result.cost,4)
        self.assertEqual(result.queries,3)
        ticks=iter(range(1000))
        result=run_probe(Engine,ops,[frozenset('a')]*10,100,clock=lambda:next(ticks))
        self.assertTrue(result.complete)
        self.assertEqual(result.queries,10)
if __name__=='__main__':unittest.main()
