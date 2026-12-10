import unittest
from test_partition_report import returned
from test_memory_path import block,capture,const,param,guard,edge,op,RAM,SID
from theseus_semantic_evidence.memory import ByteMemory
from theseus_semantic_evidence.memory_evaluator import MemoryBudget
from theseus_semantic_evidence.memory_partition import PartitionBudget,evaluate_partition
from partition_diagnostics import diagnose


def run(blocks,*,cases=16,ops=4096,blocks_cap=4096,replay_ops=256,replay_blocks=256,cells=4096,seeds=None,domains=((0,(0,1,7)),),cache=False):
    return evaluate_partition(*capture(blocks),seeds or {},ByteMemory('fixture','big',{'ram':RAM},{}),spaces={1:'ram'},domains=domains,budget=PartitionBudget(cases=cases,operations=ops,blocks=blocks_cap),replay_budget=MemoryBudget(operations=replay_ops,blocks=replay_blocks,cells=cells),cache_replays=cache)


class DiagnosticTests(unittest.TestCase):
    def test_completed_variation_has_no_pending_work(self):
        d=diagnose(run(returned(param(0))))
        self.assertEqual(d.report.outcome,'COMPLETE_VARIANT');self.assertEqual(d.cases,());self.assertEqual(d.unvisited_limits,())
    def test_aggregate_and_replay_tie_not_hidden(self):
        p=returned(const(7))
        d=diagnose(run(p,ops=0,cases=0,blocks_cap=0))
        self.assertEqual(d.unvisited_limits,('partition.cases','partition.operations','partition.blocks'))
        d=diagnose(run(p,replay_ops=0))
        self.assertEqual(d.cases[0].limits,('replay.operations',));self.assertEqual(len(d.cases),3)
        q=[block(0,[op('copy','COPY',[const(1)],{'space':'unique','offset':'1','size':1,'def':'copy'}),op('r','RETURN',[const(0),const(7)])])]
        d=diagnose(run(q,ops=1,replay_ops=1))
        self.assertEqual(d.cases[0].limits,('partition.operations','replay.operations'))
        self.assertEqual(d.unvisited_limits,('partition.operations',))
        self.assertEqual(diagnose(run(q,ops=8,replay_ops=1)).report.concrete,0)
        self.assertEqual(diagnose(run(q,ops=1,replay_ops=8)).report.concrete,0)
        self.assertEqual(diagnose(run(q,ops=8,replay_ops=8)).report.concrete,3)
    def test_unknown_return_not_budget_and_changed_seed_is_new_scope(self):
        p=returned(param(8));a=diagnose(run(p));b=diagnose(run(p,ops=8192,replay_ops=512));c=diagnose(run(p,seeds={8:5}))
        self.assertEqual([(x.reason,x.action,x.limits) for x in a.cases],[('UNKNOWN_RETURN','INSPECT_VALUE_EVIDENCE',())]*3)
        self.assertEqual(a.report.status_counts,b.report.status_counts);self.assertEqual(c.report.candidate_values,(5,));self.assertNotEqual(a.report.source.scope.seeds,c.report.source.scope.seeds)
    def test_block_and_cell_caps(self):
        p=[block(0,[],[edge(0,1,0)]),block(1,[op('r','RETURN',[const(0),const(7)])])]
        d=diagnose(run(p,blocks_cap=1,replay_blocks=1));self.assertEqual(d.cases[0].limits,('partition.blocks','replay.blocks'))
        self.assertEqual(d.unvisited_limits,('partition.blocks',))
        self.assertEqual(diagnose(run(p,blocks_cap=8,replay_blocks=2)).report.concrete,3)
        p=[block(0,[op('s','STORE',[SID,const(0),const(1)]),op('r','RETURN',[const(0),const(7)])])]
        d=diagnose(run(p,cells=0));self.assertEqual(d.cases[0].limits,('replay.cells',));self.assertEqual(diagnose(run(p,cells=1)).report.concrete,3)
    def test_unsupported_operation_and_unknown_guard(self):
        p=[block(0,[op('u','TRAP',[])])]
        d=diagnose(run(p));self.assertEqual(d.cases[0].action,'REVIEW_MODEL');self.assertEqual(d.cases[0].reason,'UNSUPPORTED_OP')
        p=[block(0,[guard('g',param(8),1,2)],[edge(0,2,0),edge(1,1,0)]),block(1,[op('r1','RETURN',[const(0),const(7)])]),block(2,[op('r2','RETURN',[const(0),const(0)])])]
        d=diagnose(run(p));self.assertEqual(d.cases[0].action,'INSPECT_VALUE_EVIDENCE');self.assertEqual(d.cases[0].reason,'UNKNOWN_GUARD')
        for mode in (True,'auto','prefix'):self.assertEqual(diagnose(run(p,cache=mode)),d)

    def test_unknown_does_not_assert_missing_seed(self):
        p=returned(param(8));d=diagnose(run(p,seeds={8:256}))
        self.assertEqual(d.cases[0].reason,'UNKNOWN_RETURN')
        self.assertEqual(d.cases[0].action,'INSPECT_VALUE_EVIDENCE')
        self.assertEqual(dict(d.report.source.scope.seeds),{8:256})

    def test_later_binding_changes_with_remaining_budget(self):
        p=returned(const(7));d=diagnose(run(p,ops=2,replay_ops=1))
        self.assertEqual(d.cases,());self.assertEqual(d.unvisited_limits,('partition.operations',))
        self.assertEqual(d.report.concrete,2)
        q=[block(0,[op('copy','COPY',[const(1)],{'space':'unique','offset':'1','size':1,'def':'copy'}),op('r','RETURN',[const(0),const(7)])])]
        d=diagnose(run(q,ops=3,replay_ops=2))
        self.assertEqual([(x.rank,x.limits) for x in d.cases],[(1,('partition.operations',))])
        self.assertEqual(d.unvisited_limits,('partition.operations',))

    def test_unvisited_limits_are_not_invented_when_domain_complete(self):
        d=diagnose(run(returned(const(7)),cases=3,ops=3,blocks_cap=3))
        self.assertEqual(d.report.outcome,'COMPLETE_UNIFORM');self.assertEqual(d.unvisited_limits,())

    def test_scope_and_model_are_not_budget_diagnoses(self):
        p=[block(0,[op('s','STORE',[const(9,4),const(0),const(1)])])]
        d=diagnose(run(p));self.assertEqual((d.cases[0].reason,d.cases[0].action,d.cases[0].limits),('UNKNOWN_SPACE','REVIEW_SCOPE',()))
        p=[block(0,[])];d=diagnose(run(p));self.assertEqual((d.cases[0].reason,d.cases[0].action),('MISSING_RETURN','REVIEW_MODEL'))

    def test_bounded_panel_and_modes(self):
        p=returned(param(0))
        # Independent direct calculation: a one-operation, one-block toy
        # function, per-case budgets admit zero or one operation/block.
        for total_ops in range(5):
            for total_blocks in range(5):
                for case_cap in range(4):
                    for local_ops in (0,1):
                        for local_blocks in (0,1):
                            remaining_ops=total_ops;remaining_blocks=total_blocks;attempted=0;wanted=[]
                            for rank in range(3):
                                if attempted==case_cap or not remaining_ops or not remaining_blocks:break
                                attempted+=1
                                if not local_blocks:
                                    wanted.append((rank,'BLOCK_LIMIT',('replay.blocks',)));continue
                                remaining_blocks-=1
                                if not local_ops:
                                    wanted.append((rank,'OP_LIMIT',('replay.operations',)));continue
                                remaining_ops-=1
                            remaining=3-attempted
                            stops=tuple(name for name,hit in [('partition.cases',attempted==case_cap),('partition.operations',remaining_ops==0),('partition.blocks',remaining_blocks==0)] if remaining and hit)
                            for mode in (False,True,'auto','prefix'):
                                d=diagnose(run(p,cases=case_cap,ops=total_ops,blocks_cap=total_blocks,replay_ops=local_ops,replay_blocks=local_blocks,cache=mode))
                                self.assertEqual([(x.rank,x.reason,x.limits) for x in d.cases],wanted)
                                self.assertEqual((d.report.attempted,d.report.unvisited,d.unvisited_limits),(attempted,remaining,stops))
