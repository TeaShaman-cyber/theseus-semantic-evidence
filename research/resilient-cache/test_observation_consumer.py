"""Educational consumer experiment, using existing analyzer and observation helper.
No external observations or automated question selection: fixed toy protocols.
"""
from itertools import product
import unittest
from observation_value import assess
from partition_report import summarize
from test_partition_diagnostics import run
from test_memory_path import block,capture,const,param,guard,edge,op,var

DOMAINS=((0,(0,1)),(1,(0,1,2,3)),(2,(0,1)))
STATES=tuple(product(*(values for _,values in DOMAINS)))


def toy():
    value=var('add',1)
    return [block(0,[guard('g',param(0),1,2)],[edge(0,2,0),edge(1,1,0)]),
            block(1,[op('add','INT_ADD',[param(1),const(1)],value),op('r1','RETURN',[const(0),value])]),
            block(2,[op('r2','RETURN',[const(0),const(0)])])]


def oracle(state):
    mode,x,_=state
    return x+1 if mode else 0


def toy_table(result):
    # Explicitly retain every declared hypothesis, including unvisited ones.
    assert result.domains==DOMAINS
    assert len(result.cases)+result.unvisited==len(STATES)
    rows=[]
    for i,state in enumerate(STATES):
        value=None
        if i<len(result.cases):
            case=result.cases[i]
            assert case.scope.seeds==tuple(enumerate(state))
            if case.status=='RETURN' and case.return_reached:value=case.return_value
        rows.append((i,value,state))
    return tuple(rows)


class ConsumerTests(unittest.TestCase):
    def test_existing_analyzer_and_fixed_observation_contract(self):
        for cache in (False,True,'auto','prefix'):
            with self.subTest(cache=cache):
                result=run(toy(),domains=DOMAINS,cache=cache)
                self.assertEqual(summarize(result).outcome,'COMPLETE_VARIANT')
                rows=toy_table(result)
                self.assertEqual(tuple(v for _,v,_ in rows),tuple(map(oracle,STATES)))
                for cols,want in [((),(5,5,5)),((0,),(5,4,1)),((1,),(5,2,2)),((2,),(5,5,5)),((0,1),(5,1,1)),((0,2),(5,4,1)),((1,2),(5,2,2))]:
                    r=assess(rows,cols);self.assertEqual((r.before,r.worst,r.best),want)
                # Predeclared toy protocols, not a decision engine.
                costs=[0,0,0];resolved=[0,0,0]
                for state in STATES:
                    mode,x,_=state
                    protocols=((0,1,2),(1,0),(0,) if mode==0 else (0,1))
                    for i,cols in enumerate(protocols):
                        selected=[row for row in rows if all(row[2][c]==state[c] for c in cols)]
                        values={v for _,v,_ in selected}
                        # independent answer check, not just cardinality
                        self.assertEqual(values,{oracle(state)})
                        self.assertEqual(assess(tuple(selected),()).status,'ALREADY_UNIFORM')
                        costs[i]+=len(cols);resolved[i]+=1
                self.assertEqual(costs,[48,32,24]);self.assertEqual(resolved,[16,16,16])
    def test_unknown_suffix_cannot_be_excluded(self):
        result=run(toy(),domains=DOMAINS,cases=8)
        rows=toy_table(result)
        self.assertEqual(summarize(result).outcome,'INCOMPLETE_WITH_VALUES')
        self.assertEqual(sum(v is None for _,v,_ in rows),8)
        for cols in ((),(0,),(0,1),(0,1,2)):
            self.assertEqual(assess(rows,cols).status,'INSUFFICIENT_EVIDENCE')
        # Dropping unknown states falsely makes the full-domain target appear uniform.
        self.assertEqual(assess(tuple(row for row in rows if row[1] is not None),()).status,'ALREADY_UNIFORM')
    def test_observation_contract_depends_on_question(self):
        result=run(toy(),domains=DOMAINS)
        rows=toy_table(result)
        # Same states and observations, different explicitly declared target: x.
        changed=tuple((i,state[1],state) for i,_,state in rows)
        self.assertEqual(assess(changed,(0,)).status,'NO_TARGET_REDUCTION')
        self.assertEqual(assess(changed,(1,)).status,'RESOLVES')
        self.assertEqual(assess(rows,(1,)).status,'GUARANTEED_REDUCTION')
