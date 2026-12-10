import itertools,unittest
from observation_value import assess


class ObservationTests(unittest.TestCase):
    def test_target_relevant_vs_irrelevant_information(self):
        rows=((0,0,(0,0)),(1,0,(0,1)),(2,1,(1,0)),(3,1,(1,1)))
        a=assess(rows,(0,));b=assess(rows,(1,))
        self.assertEqual((a.status,a.before,a.worst,a.best),('RESOLVES',2,1,1))
        self.assertEqual((b.status,b.before,b.worst,b.best),('NO_TARGET_REDUCTION',2,2,2))
        self.assertEqual(a.branch_sizes,b.branch_sizes)
    def test_complementarity(self):
        rows=tuple((2*x+y,x^y,(x,y)) for x,y in itertools.product(range(2),repeat=2))
        self.assertEqual(assess(rows,(0,)).status,'NO_TARGET_REDUCTION')
        self.assertEqual(assess(rows,(1,)).status,'NO_TARGET_REDUCTION')
        self.assertEqual(assess(rows,(0,1)).status,'RESOLVES')
    def test_partial_and_unknown_never_claim_resolution(self):
        rows=((0,0,(0,)),(1,1,(1,)),(2,None,(1,)))
        r=assess(rows,(0,));self.assertEqual(r.status,'INSUFFICIENT_EVIDENCE');self.assertIsNone(r.worst)
        self.assertEqual(assess(((0,0,(None,)),(1,1,(1,))),(0,)).status,'INSUFFICIENT_EVIDENCE')
        self.assertEqual(assess((),()).status,'INSUFFICIENT_EVIDENCE')
    def test_unequal_branches_and_already_uniform(self):
        rows=((0,0,(0,)),(1,0,(1,)),(2,1,(1,)),(3,2,(1,)))
        r=assess(rows,(0,));self.assertEqual((r.status,r.before,r.worst,r.best),('OUTCOME_DEPENDENT',3,3,1))
        self.assertEqual(assess(((0,7,(0,)),(1,7,(1,))),(0,)).status,'ALREADY_UNIFORM')
        self.assertEqual(assess(((0,0,(0,)),(1,1,(1,)),(2,2,(1,))),(0,)).status,'GUARANTEED_REDUCTION')
    def test_invalid_identity_and_selection(self):
        for rows,cols in [(((0,0,(0,)),(0,1,(1,))),(0,)),(((0,0,(0,)),),(1,)),(((0,0,(0,)),),(0,0)),(((0,0,(0,)),(1,1,())),(0,))]:
            with self.assertRaises(ValueError):assess(rows,cols)
    def test_exhaustive_finite_oracle(self):
        # All binary target and observation columns on four labeled rows.
        for target in itertools.product(range(2),repeat=4):
            for left in itertools.product(range(2),repeat=4):
                for right in itertools.product(range(2),repeat=4):
                    rows=tuple((i,target[i],(left[i],right[i])) for i in range(4))
                    for cols in ((),(0,),(1,),(0,1)):
                        r=assess(rows,cols)
                        # independent pairwise agreement oracle, no grouping implementation
                        counts=[len({target[j] for j in range(4) if all(rows[i][2][c]==rows[j][2][c] for c in cols)}) for i in range(4)]
                        self.assertEqual((r.before,r.worst,r.best),(len(set(target)),max(counts),min(counts)))
                        self.assertEqual(sum(r.branch_sizes),4)
