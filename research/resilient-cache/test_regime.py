import unittest
from regime import Sensor,Case,Memory

class RegimeTests(unittest.TestCase):
    def test_sensor_uses_only_completed_prefix(self):
        s=Sensor(4)
        for i in range(4):s.observe('query','a',frozenset())
        k=s.key()
        for i in range(20):s.observe('query',str(i),frozenset('z'))
        self.assertEqual(s.key(),k)
    def test_censored_lower_bound_not_point_estimate(self):
        a=Case('a','1',(0,0,0),{'direct':40,'journal':100},{'compact':90})
        b=Case('b','2',(0,0,0),{'direct':42,'journal':100},{'compact':90})
        m=Memory.fit([a,b],'scope')
        self.assertEqual(m.choose((0,0,0),'scope'),('CANDIDATE','direct'))
        self.assertEqual(m.choose((1,1,1),'scope'),('UNKNOWN','journal'))
        self.assertEqual(m.choose((0,0,0),'other'),('UNKNOWN','journal'))
        self.assertEqual(Memory.loads(m.dumps()).dumps(),m.dumps())
    def test_insufficient_lower_bound(self):
        a=Case('a','1',(0,0,0),{'direct':40,'journal':100},{'compact':41})
        b=Case('b','2',(0,0,0),{'direct':42,'journal':100},{'compact':43})
        self.assertEqual(Memory.fit([a,b],'s').choose((0,0,0),'s'),('UNKNOWN','journal'))
    def test_duplicate_seed_does_not_create_support(self):
        a=Case('a','1',(0,0,0),{'direct':40,'journal':100,'compact':90},{})
        b=Case('b','1',(0,0,0),{'direct':42,'journal':100,'compact':90},{})
        self.assertEqual(Memory.fit([a,b],'s').choose((0,0,0),'s'),('UNKNOWN','journal'))
    def test_conflict(self):
        rows=[Case('a','1',(0,0,0),{'direct':40,'journal':100,'compact':90},{}),
              Case('b','2',(0,0,0),{'direct':42,'journal':100,'compact':90},{}),
              Case('c','3',(0,0,0),{'direct':100,'journal':40,'compact':90},{})]
        self.assertEqual(Memory.fit(rows,'s').choose((0,0,0),'s'),('UNKNOWN','journal'))
    def test_invalid_evidence(self):
        with self.assertRaises(ValueError):
            Memory.fit([Case('a','1',(0,0,0),{'direct':1,'journal':0},{'compact':1})],'s')
    def test_seed_consensus_keeps_counterexample(self):
        rows=[Case(str(i),str(i),(0,0,0),{'direct':40,'journal':100,'compact':90},{}) for i in range(5)]
        rows.append(Case('against','5',(0,0,0),{'direct':100,'journal':40,'compact':90},{}))
        m=Memory.fit(rows,'s',mode='consensus')
        self.assertEqual(m.choose((0,0,0),'s'),('CANDIDATE','direct'))
        self.assertEqual(len(m.rows),6)
        self.assertEqual(Memory.loads(m.dumps()).dumps(),m.dumps())
if __name__=='__main__':unittest.main()
