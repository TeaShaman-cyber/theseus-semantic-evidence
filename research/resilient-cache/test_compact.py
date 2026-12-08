import unittest
from itertools import product
from compact import CompactHistory, PackedDirect
from coalesced import CoalescedCache
from experiment import oracle

class CompactTests(unittest.TestCase):
    def make(self,limit=2):
        return CompactHistory({'a':{'b'},'b':set(),'c':set(),'d':set()},4,limit,'sha')
    def test_equivalent_history(self):
        for limit in (1,2,3):
            for length in range(6):
                for sequence in product('abc',repeat=length):
                    graph={u:set() for u in 'abc'}
                    a=CompactHistory(graph,4,limit,'sha')
                    b=CoalescedCache(graph,4,limit,'sha')
                    a.query('a');b.query('a')
                    for u in sequence:
                        graph[u].symmetric_difference_update({u})
                        a.replace(u,graph[u]);b.replace(u,graph[u])
                        self.assertEqual(a.history,b.history)
                    self.assertEqual(a.query('a'),b.query('a'))
                    self.assertEqual(a.stats,b.stats)
    def test_every_history_bit(self):
        c=self.make();c.query('a');c.replace('b',{'d'})
        original=c.history
        for bit in range(len(original)*8):
            c=self.make();c.query('a');c.replace('b',{'d'})
            data=bytearray(c.history);data[bit//8]^=1<<(bit%8)
            c.history=bytes(data)
            self.assertEqual(c.query('a'),frozenset('abd'))
            self.assertEqual(c.stats['journal_corrupt'],1)
    def test_old_valid_history(self):
        c=self.make();c.query('a')
        old=(c.history,c.history_digest)
        c.replace('b',{'d'})
        c.history,c.history_digest=old
        self.assertEqual(c.query('a'),frozenset('abd'))
        self.assertEqual(c.stats['journal_corrupt'],1)
    def test_recovery_before_edit(self):
        c=self.make();c.query('a');c.replace('b',{'d'})
        c.inject_journal();c.replace('d',{'c'})
        self.assertEqual(c.query('a'),frozenset('abcd'))
        self.assertEqual(c.stats['journal_corrupt'],1)
    def test_direct_oracle(self):
        g={'a':{'b'},'b':{'c'},'c':{'a'},'d':set()}
        p={'a','c','d'};c=PackedDirect(g,retained=p)
        for u in g:
            g[u]={'d'};c.replace(u,g[u])
            for s in p:
                for d in (set(),{'b'}):
                    self.assertEqual(c.query(s,d),oracle(g,p,s,d))
        self.assertEqual(len(c.cache),0)
        with self.assertRaises(ValueError):c.query('a',{'a'})
        with self.assertRaises(ValueError):c.replace('a',{'missing'})
if __name__=='__main__':unittest.main()
