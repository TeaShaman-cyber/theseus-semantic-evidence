import unittest
from test_memory_path import block,capture,const,param,guard,edge,op,RAM
from theseus_semantic_evidence.memory import ByteMemory
from theseus_semantic_evidence.memory_evaluator import MemoryBudget
from theseus_semantic_evidence.memory_partition import PartitionBudget,evaluate_partition
from partition_report import summarize


def replay(blocks,domains=(),limit=16,ops=4096,cache=False):
    return evaluate_partition(*capture(blocks),{},ByteMemory('fixture','big',{'ram':RAM},{}),spaces={1:'ram'},domains=domains,budget=PartitionBudget(cases=limit,operations=ops),replay_budget=MemoryBudget(),cache_replays=cache)


def returned(v):return [block(0,[op('r','RETURN',[const(0),v])])]


class ReportTests(unittest.TestCase):
    def test_completed_variation_not_incomplete(self):
        domains=((0,(0,1,7,255)),)
        result=replay(returned(param(0)),domains)
        r=summarize(result)
        self.assertIs(r.source,result)
        self.assertEqual((r.outcome,r.candidate_values,r.attempted,r.concrete,r.unvisited),('COMPLETE_VARIANT',(0,1,7,255),4,4,0))
        self.assertEqual(r.return_reached,4)
        self.assertIsNone(result.common_return)
    def test_zero_is_valid_uniform_value(self):
        r=summarize(replay(returned(const(0)),((0,(0,1)),)))
        self.assertEqual((r.outcome,r.candidate_values,r.source.common_return),('COMPLETE_UNIFORM',(0,),0))
    def test_unvisited_agreement_not_uniform(self):
        r=summarize(replay(returned(const(7)),((0,(0,1,2)),),limit=2))
        self.assertEqual((r.outcome,r.candidate_values,r.concrete,r.unvisited),('INCOMPLETE_WITH_VALUES',(7,),2,1))
        self.assertEqual(r.unknown_attempted,0)
        self.assertIsNone(r.source.common_return)
    def test_return_unknown_is_not_unreached(self):
        r=summarize(replay(returned(param(8))))
        self.assertEqual((r.outcome,r.return_reached,r.unknown_return,r.not_reached,r.unvisited),('INCOMPLETE_NO_VALUES',1,1,0,0))
        self.assertEqual(r.status_counts,(('UNKNOWN_RETURN',1),))
        r=summarize(replay(returned(const(7)),limit=0))
        self.assertEqual((r.return_reached,r.not_reached,r.unvisited),(0,0,1))
    def test_mixed_and_cache_equivalence(self):
        blocks=[block(0,[guard('g',param(0),1,2)],[edge(0,2,0),edge(1,1,0)]),block(1,[op('r1','RETURN',[const(0),const(7)])]),block(2,[op('r2','RETURN',[const(0),param(8)])])]
        domains=((0,(0,1,2,255)),)
        expected=summarize(replay(blocks,domains))
        self.assertEqual((expected.outcome,expected.concrete,expected.unknown_return,expected.not_reached,expected.unvisited),('INCOMPLETE_WITH_VALUES',3,1,0,0))
        self.assertEqual(expected.status_counts,(('RETURN',3),('UNKNOWN_RETURN',1)))
        for mode in (True,'auto','prefix'):
            self.assertEqual(summarize(replay(blocks,domains,cache=mode)),expected)
        limited=summarize(replay(blocks,domains,ops=1))
        self.assertEqual((limited.concrete,limited.unknown_return,limited.not_reached,limited.unvisited),(0,0,1,3))

    def test_independent_scalar_panel(self):
        # Independent direct-function oracle for the owned toy programs only.
        values=(0,1,7,255)
        domains=((0,values),)
        branch=[block(0,[guard('g',param(0),1,2)],[edge(0,2,0),edge(1,1,0)]),block(1,[op('r1','RETURN',[const(0),const(7)])]),block(2,[op('r2','RETURN',[const(0),param(8)])])]
        fixtures=[(returned(param(0)),lambda x:x,1),(returned(const(0)),lambda x:0,1),(returned(param(8)),lambda x:None,1),(branch,lambda x:7 if x else None,2)]
        for blocks,fn,cost in fixtures:
            for limit in range(6):
                for ops in range(9):
                    remaining=ops;statuses=[];known=[];reached=0;attempted=0
                    for x in values[:limit]:
                        if not remaining:break
                        attempted+=1
                        if remaining<cost:
                            remaining=0;statuses.append('OP_LIMIT');break
                        remaining-=cost;reached+=1;v=fn(x)
                        statuses.append('UNKNOWN_RETURN' if v is None else 'RETURN')
                        if v is not None:known.append(v)
                    unvisited=len(values)-attempted;distinct=tuple(sorted(set(known)))
                    complete=len(known)==len(values)
                    outcome=('COMPLETE_UNIFORM' if len(distinct)==1 else 'COMPLETE_VARIANT') if complete else ('INCOMPLETE_WITH_VALUES' if known else 'INCOMPLETE_NO_VALUES')
                    counts=tuple((s,statuses.count(s)) for s in sorted(set(statuses)))
                    for mode in (False,True,'auto','prefix'):
                        with self.subTest(cost=cost,limit=limit,ops=ops,mode=mode):
                            r=summarize(replay(blocks,domains,limit=limit,ops=ops,cache=mode))
                            self.assertEqual((r.outcome,r.candidate_values,r.attempted,r.concrete,r.return_reached,r.unknown_return,r.not_reached,r.unvisited,r.status_counts),(outcome,distinct,attempted,len(known),reached,reached-len(known),attempted-reached,unvisited,counts))
                            self.assertEqual([dict(c.scope.seeds)[0] for c in r.source.cases],list(values[:attempted]))
                            self.assertEqual(r.source.common_return,distinct[0] if complete and len(distinct)==1 else None)
