import unittest
from itertools import product
from batch_criteria import delta,condense
from practical_criteria import oracle

class BatchTests(unittest.TestCase):
    def compare(self,g,roots):
        want=[oracle(g,ss) for _,ss in roots]
        for f in (delta,condense):
            self.assertEqual(f(g,roots)[0],want)
    def test_all_three_node_digraphs(self):
        vs=range(3);edges=list(product(vs,repeat=2))
        roots=[(str(i),[u for u in vs if i>>u&1]) for i in range(8)]
        for mask in range(1<<len(edges)):
            g={u:set() for u in vs}
            for i,(u,v) in enumerate(edges):
                if mask>>i&1:g[u].add(v)
            self.compare(g,roots)
    def test_long_chain_cycle(self):
        g={i:{i+1} for i in range(2500)}
        g[2500]={2499}
        self.compare(g,[('a',[0]),('b',[1000]),('c',[2500]),('empty',[])])
    def test_no_criteria(self):
        self.compare({1:{1}},[])
    def test_duplicate_roots_distinct_criteria(self):
        self.compare({1:{2},2:set()},[('a',[1,1]),('a',[1]),('b',[2])])
if __name__=='__main__':unittest.main()
