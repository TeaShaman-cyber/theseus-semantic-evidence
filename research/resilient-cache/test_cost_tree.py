import unittest
from cost_tree import Sample, fit, choose, decision_cost

class CostTreeTests(unittest.TestCase):
    def row(self,i,x,costs):
        return Sample(str(i),'g'+str(i),tuple(x),tuple(costs))
    def test_loss_not_accuracy(self):
        rows=[self.row(0,[0],[1,2,100]),self.row(1,[0],[1,2,100]),
              self.row(2,[0],[1000,1,1000])]
        self.assertEqual(choose(fit(rows,'classification'),(0,)),('CANDIDATE','direct'))
        self.assertEqual(choose(fit(rows,'cost'),(0,)),('CANDIDATE','journal'))
    def test_splits_and_negative_costs(self):
        rows=[self.row(i,[i],[1,100,100] if i<3 else [100,1,100]) for i in range(6)]
        t=fit(rows,'cost')
        self.assertEqual(choose(t,(1,)),('CANDIDATE','direct'))
        self.assertEqual(choose(t,(4,)),('CANDIDATE','journal'))
        self.assertEqual(choose(t,(7,)),('UNKNOWN','direct'))
        self.assertEqual(decision_cost(rows[5],'direct','cost'),99)
    def test_determinism(self):
        rows=[self.row(i,[i],[1,100,100] if i<3 else [100,1,100]) for i in range(6)]
        self.assertEqual(fit(rows,'cost'),fit(list(reversed(rows)),'cost'))
    def test_bad_rows(self):
        with self.assertRaises(ValueError):fit([self.row(0,[1],[0,2,3])],'cost')
        with self.assertRaises(ValueError):fit([],'cost')
        with self.assertRaises(ValueError):fit([self.row(0,[1],[1,2,3])],'bad')
    def test_leaf_support(self):
        rows=[self.row(i,[i],[1,100,100] if i<2 else [100,1,100]) for i in range(5)]
        self.assertNotIn('feature',fit(rows,'cost')['root'])
if __name__=='__main__':unittest.main()
