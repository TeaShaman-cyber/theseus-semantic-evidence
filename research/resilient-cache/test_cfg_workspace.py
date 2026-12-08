import unittest
from itertools import product
from theseus_semantic_evidence.access import AddressSpaceSpec
from theseus_semantic_evidence.memory import ByteMemory
from theseus_semantic_evidence.memory_evaluator import MemoryBudget,evaluate_memory
from theseus_semantic_evidence.memory_partition import PartitionBudget,evaluate_partition
from cfg_workspace import evaluate,evaluate_workspace_partition,LocalMemory
from test_memory_path import capture,diamond,swap_loop
from test_prefix_replay import grouped

class CFGWorkspaceTests(unittest.TestCase):
    def initial(self):
        return ByteMemory('fixture','big',{'ram':AddressSpaceSpec(8,2)},{('ram',0):23})
    def test_snapshot_isolation(self):
        initial=self.initial();m=LocalMemory(initial)
        self.assertIs(m.snapshot(),initial)
        m.write_int('ram',0,1,7);a=m.snapshot()
        m.write_int('ram',0,1,None)
        self.assertEqual(a.read_int('ram',0,1),7)
        self.assertEqual(initial.read_int('ram',0,1),23)
        self.assertIsNone(m.snapshot().read_int('ram',0,1))
        with self.assertRaises(TypeError):m.known['ram',0]=3
    def test_cfg_limits(self):
        for graph,seeds in [(diamond(),{}),(diamond(),{0:0}),(diamond(),{0:1}),(swap_loop(),{})]:
            for o,b,c in product(range(14),range(5),range(1,6)):
                initial=self.initial();args=(*capture(graph),seeds,initial)
                kw=dict(spaces={1:'ram'},budget=MemoryBudget(operations=o,blocks=b,cells=c),follow_cfg=True)
                self.assertEqual(evaluate(*args,**kw),evaluate_memory(*args,**kw))
                self.assertEqual(dict(initial.known),{('ram',0):23})
    def test_prefix_partition_limits(self):
        for g,dom in [(diamond(),((0,(0,1,2,255,256)),)),(swap_loop(),((99,(0,1,2)),)),(grouped(),((0,(1,2,3)),(99,(4,5,6))))]:
            for cap,mode,limit in product((0,1,2,16),(False,True,'auto','prefix'),(0,4,20,256)):
                m=self.initial();args=(*capture(g),{},m)
                kw=dict(spaces={1:'ram'},domains=dom,budget=PartitionBudget(cases=12,operations=limit,blocks=limit),replay_budget=MemoryBudget(),cache_replays=mode,prefix_nodes=cap)
                self.assertEqual(evaluate_workspace_partition(*args,**kw),evaluate_partition(*args,**kw))
                self.assertEqual(dict(m.known),{('ram',0):23})
if __name__=='__main__':unittest.main()
