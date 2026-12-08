import unittest
from recurring import compile_rule, Registry

class RecurringTests(unittest.TestCase):
    def test_learned_rule_and_negative_alternatives(self):
        r=compile_rule('profile','scope','graph',{'direct':100,'journal':50,'compact':60},'evidence')
        p=Registry([r])
        self.assertEqual(p.choose('profile','scope','graph').action,'journal')
        self.assertEqual(dict(r.costs)['compact'],60)
        self.assertEqual(Registry.loads(p.dumps()).dumps(),p.dumps())
    def test_change_requires_revalidation(self):
        r=compile_rule('profile','scope','graph',{'direct':100,'journal':50,'compact':60},'evidence')
        p=Registry([r])
        for a,b,c in [('profile','other','graph'),('profile','scope','other'),('new','scope','graph')]:
            self.assertEqual(p.choose(a,b,c).status,'UNKNOWN')
            self.assertEqual(p.choose(a,b,c).action,'direct')
    def test_weak_advantage(self):
        p=Registry([compile_rule('profile','scope','graph',{'direct':100,'journal':95,'compact':101},'evidence')])
        self.assertEqual(p.choose('profile','scope','graph').action,'direct')
    def test_no_evidence_mutation(self):
        costs={'direct':100,'journal':50,'compact':60}
        r=compile_rule('profile','scope','graph',costs,'evidence');p=Registry([r]);old=p.dumps()
        costs['journal']=500
        self.assertEqual(p.dumps(),old)
        self.assertEqual(p.choose('profile','scope','graph').action,'journal')
if __name__=='__main__':unittest.main()
