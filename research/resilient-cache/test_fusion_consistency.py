"""Finite measurement-set fixtures; no target or external acquisition."""
import itertools
import unittest
from fusion_consistency import explain
from theseus_semantic_evidence.fusion import combine


def row(identity,kind,values=(),family='lab'):
    return dict(id=identity,scope='toy-measurement',kind=kind,values=list(values),family=family,reason='missing' if kind=='unknown' else None)


def test_scope(rows):
    return explain('toy-measurement',rows)


class ConsistencyTests(unittest.TestCase):
    def test_pairwise_agreement_can_hide_joint_empty_bound(self):
        rows=[row('a','bound',(0,1)),row('b','bound',(1,2)),row('c','bound',(0,2))]
        for pair in itertools.combinations(rows,2):
            self.assertEqual(combine('toy-measurement',pair)['status'],'BOUNDED')
        r=test_scope(rows)
        self.assertEqual(r.aggregate['status'],'BOUND_EMPTY')
        self.assertEqual(r.empty_bound_support,('a','b','c'))
        self.assertEqual(r.witness_conflicts,())
    def test_witness_conflict_preserves_all_direct_pairs_and_values(self):
        rows=[row('a','bound',(1,2)),row('b','bound',(0,1)),row('w','witness',(0,2)),row('c','candidate',(7,))]
        r=test_scope(rows)
        self.assertEqual(r.aggregate['status'],'CONFLICT')
        self.assertEqual(r.witness_conflicts,(('w','a',(0,)),('w','b',(2,))))
        self.assertIsNone(r.empty_bound_support)
        self.assertEqual(r.aggregate['candidate_outside_bound'],[7])
    def test_candidate_agreement_and_unknown_do_not_create_witnesses(self):
        r=test_scope([row('a','bound',()),row('b','candidate',(1,)),row('c','candidate',(1,)),row('u','unknown')])
        self.assertEqual(r.aggregate['status'],'BOUND_EMPTY')
        self.assertEqual(r.empty_bound_support,('a',))
        self.assertEqual(r.witness_conflicts,())
        self.assertEqual(r.aggregate['unknowns'],['u'])
    def test_canonical_support_order_and_redundant_bounds(self):
        rows=[row('a','bound',(0,1)),row('b','bound',(1,2)),row('c','bound',(0,2)),row('d','bound',(0,1,2))]
        for p in itertools.permutations(rows):
            r=test_scope([*p,p[0]])
            self.assertEqual(r.empty_bound_support,('a','b','c'))
            self.assertEqual(r.aggregate,combine('toy-measurement',rows))
    def test_scope_and_identity_collisions_not_silently_combined(self):
        with self.assertRaises(ValueError):test_scope([row('a','bound',(1,)),row('a','bound',(2,))])
        with self.assertRaises(ValueError):test_scope([{**row('a','bound',(1,)),'scope':'different'}])
    def test_independent_finite_oracle(self):
        universe=set(range(3));sets=[{i for i in universe if mask>>i&1} for mask in range(8)]
        for a,b,c,w in itertools.product(sets,repeat=4):
            bounds={'a':a,'b':b,'c':c}
            rows=[row(k,'bound',v) for k,v in bounds.items()]
            if w:rows.append(row('w','witness',w))
            r=test_scope(rows)
            common={v for v in universe if all(v in s for s in bounds.values())}
            self.assertEqual(r.aggregate['bound'],sorted(common))
            self.assertEqual(r.witness_conflicts,tuple(('w',k,tuple(sorted(v for v in w if v not in s))) for k,s in bounds.items() if not w<=s))
            if common:self.assertIsNone(r.empty_bound_support)
            else:
                core=r.empty_bound_support;self.assertTrue(core)
                self.assertFalse(any(all(v in bounds[k] for k in core) for v in universe))
                for removed in core:
                    self.assertTrue(any(all(v in bounds[k] for k in core if k!=removed) for v in universe))
