import unittest
from exposure import Lease
from racing import Probe

class LeaseTests(unittest.TestCase):
    def test_expiration_is_not_validation(self):
        l=Lease(2)
        self.assertEqual(l.choose(True),'direct')
        self.assertEqual(l.choose(True),'direct')
        self.assertEqual(l.choose(True),'journal')
        self.assertTrue(l.due)
        l.review(100,Probe(40,True,256))
        self.assertEqual(l.choose(True),'journal')
        l.review(100,Probe(42,True,256))
        self.assertEqual(l.choose(True),'direct')
    def test_negative_and_censored_retained(self):
        l=Lease(1)
        l.choose(True);l.choose(True)
        l.review(100,Probe(86,False,4))
        self.assertEqual(l.choose(True),'journal')
        self.assertFalse(l.due)
        self.assertEqual(len(l.history),1)
        self.assertFalse(l.history[0]['probe']['complete'])
    def test_unknown_does_not_consume(self):
        l=Lease(1)
        self.assertEqual(l.choose(False),'journal')
        self.assertEqual(l.choose(True),'direct')
        self.assertEqual(l.remaining,0)
    def test_bad_evidence(self):
        l=Lease(1)
        with self.assertRaises(ValueError):l.review(100,Probe(10,True,256))
        l.choose(True);l.choose(True)
        with self.assertRaises(ValueError):l.review(100,Probe(80,False,3))
        self.assertTrue(l.due)
if __name__=='__main__':unittest.main()
