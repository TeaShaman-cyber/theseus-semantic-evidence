import unittest
from coalesced import CoalescedCache
class CoalescedTests(unittest.TestCase):
    def make(self,limit=2):
        return CoalescedCache({'a':{'b'},'b':set(),'c':set(),'d':set()},4,limit,'sha')
    def test_hot_unrelated_edits(self):
        c=self.make();c.query('a')
        for _ in range(100):
            c.replace('c',{'d'});c.replace('c',set())
        self.assertEqual(c.query('a'),frozenset('ab'))
        self.assertEqual(c.stats['hits'],1)
        self.assertEqual(c.floor,0)
    def test_repeated_relevant_edit(self):
        c=self.make();c.query('a')
        c.replace('b',{'d'});c.replace('b',set());c.replace('b',{'c'})
        self.assertEqual(c.query('a'),frozenset('abc'))
        self.assertEqual(c.stats['stale'],1)
    def test_evicted_latest_floor(self):
        c=self.make();c.query('a')
        c.replace('b',{'d'});c.replace('c',{'d'});c.replace('d',{'c'})
        self.assertEqual(c.floor,1)
        self.assertEqual(c.query('a'),frozenset('abcd'))
        self.assertEqual(c.stats['rollover'],1)
    def test_floor_equality(self):
        c=self.make();c.replace('b',{'d'});c.query('a')
        c.replace('c',{'d'});c.replace('d',{'c'})
        self.assertEqual(c.floor,1)
        self.assertEqual(c.query('a'),frozenset('abcd'))
        self.assertEqual(c.stats['stale'],1)
    def test_recent_replacement_moves_to_end(self):
        c=self.make();c.query('a')
        c.replace('c',{'a'});c.replace('d',{'a'});c.replace('c',set());c.replace('b',{'d'})
        self.assertEqual(c.floor,2)
        self.assertEqual(c.query('a'),frozenset('abd'))
    def test_corruption(self):
        c=self.make();c.query('a');c.replace('b',{'c'})
        c.inject_journal()
        self.assertEqual(c.query('a'),frozenset('abc'))
        self.assertEqual(c.stats['journal_corrupt'],1)
        c.inject('a',(),'dependency')
        self.assertEqual(c.query('a'),frozenset('abc'))
        self.assertEqual(c.stats['corrupt'],1)
    def test_noop_and_deletion(self):
        c=self.make();c.query('a',{'b'})
        c.replace('b',{'d'});c.replace('b',{'d'})
        self.assertEqual(c.revision,1)
        self.assertEqual(c.query('a',{'b'}),frozenset('a'))
        self.assertEqual(c.stats['hits'],1)
    def test_exhaustive_history_coverage(self):
        from itertools import product
        checked=0
        for limit in (1,2,3):
            for length in range(6):
                for sequence in product('abc',repeat=length):
                    c=CoalescedCache({u:set() for u in 'abc'},4,limit,'sha')
                    state=set()
                    for u in sequence:
                        state.symmetric_difference_update({u})
                        c.replace(u,{u} if u in state else set())
                    floor,records=c._read_history()
                    self.assertEqual(c.revision,length)
                    self.assertLessEqual(len(records),limit)
                    for r in range(floor,length+1):
                        actual=set(sequence[r:])
                        predicted={c.names[u] for u,t in records if t>r}
                        self.assertEqual(actual,predicted)
                        checked+=1
        self.assertGreater(checked,0)
        print('history coverage cases:',checked)

if __name__=='__main__':unittest.main()
