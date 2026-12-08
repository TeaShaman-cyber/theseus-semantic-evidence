import unittest
from decision import Experience, Policy, scope, features

class DecisionTests(unittest.TestCase):
    def row(self, f, costs, ident='a'):
        return Experience(ident,scope(),f,costs)
    def test_negative_experience_is_retained(self):
        f=features(100,50,[(1,0),(1,0)],['x'])
        p=Policy.fit([self.row(f,{'direct':100,'journal':50,'compact':200})])
        self.assertEqual(p.choose(f,scope()).action,'journal')
        self.assertEqual(p.rows[0].costs['compact'],200)
        self.assertEqual(Policy.loads(p.dumps()).dumps(),p.dumps())
    def test_unknown_scope_and_features(self):
        f=features(100,50,[(1,0),(1,0)],['x'])
        p=Policy.fit([self.row(f,{'direct':100,'journal':50,'compact':200})])
        self.assertEqual(p.choose(f,'changed').status,'UNKNOWN')
        self.assertEqual(p.choose(features(10000,1,[],[]),scope()).status,'UNKNOWN')
        self.assertEqual(p.choose(f,'changed').action,'direct')
    def test_conflicting_evidence(self):
        f=features(100,50,[(1,0),(1,0)],['x'])
        p=Policy.fit([self.row(f,{'direct':100,'journal':50,'compact':200}),self.row(f,{'direct':100,'journal':250,'compact':40},'b')])
        self.assertEqual(p.choose(f,scope()).status,'UNKNOWN')
    def test_no_automatic_promotion(self):
        f=features(100,50,[(1,0),(1,0)],['x'])
        p=Policy.fit([self.row(f,{'direct':100,'journal':50,'compact':200})])
        new=self.row(f,{'direct':20,'journal':500,'compact':200},'b')
        q=Policy.fit([*p.rows,new])
        self.assertEqual(p.choose(f,scope()).action,'journal')
        self.assertNotEqual(p.digest,q.digest)
    def test_invalid_evidence(self):
        f=features(100,50,[(1,0),(1,0)],['x'])
        with self.assertRaises(ValueError):Policy.fit([self.row(f,{'direct':0,'journal':50,'compact':200})])
if __name__=='__main__':unittest.main()
