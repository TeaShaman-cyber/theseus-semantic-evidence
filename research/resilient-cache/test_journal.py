import unittest
from journal import JournalCache

class JournalTests(unittest.TestCase):
    def make(self, limit=2, checksum='crc'):
        return JournalCache({'a':{'b'},'b':set(),'c':{'d'},'d':set()},4,limit,checksum)
    def test_irrelevant_edit_and_relevant_edit(self):
        c=self.make()
        self.assertEqual(c.query('a'),frozenset('ab'))
        c.replace('c',set())
        self.assertEqual(c.query('a'),frozenset('ab'))
        self.assertEqual(c.stats['hits'],1)
        c.replace('b',{'d'})
        self.assertEqual(c.query('a'),frozenset('abd'))
        self.assertEqual(c.stats['stale'],1)
    def test_rollover_boundary(self):
        c=self.make()
        c.query('a')
        c.replace('c',set());c.replace('c',{'d'})
        self.assertEqual(c.query('a'),frozenset('ab')) # exactly covers revision zero
        self.assertEqual(c.stats['hits'],1)
        c.replace('b',{'d'});c.replace('c',set());c.replace('c',{'d'})
        self.assertEqual(c.query('a'),frozenset('abd'))
        self.assertEqual(c.stats['rollover'],1)
    def test_entry_faults(self):
        for checksum in ('crc','sha'):
            for field in ('revision','dependency','checksum'):
                c=self.make(checksum=checksum);c.query('a')
                c.inject('a',(),field)
                self.assertEqual(c.query('a'),frozenset('ab'))
                self.assertEqual(c.stats['corrupt'],1)
    def test_journal_fault_recovery(self):
        c=self.make();c.query('a')
        c.replace('b',{'d'});c.inject_journal()
        self.assertEqual(c.query('a'),frozenset('abd'))
        self.assertEqual(c.stats['journal_corrupt'],1)
    def test_key_and_projection(self):
        c=JournalCache({'a':{'b'},'b':{'c'},'c':set()},4,2,'crc',{'a','c'})
        self.assertEqual(c.query('a'),frozenset('ac'))
        self.assertEqual(c.query('a',{'b'}),frozenset('a'))
        c.replace('b',set())
        self.assertEqual(c.query('a'),frozenset('a'))
        self.assertEqual(c.query('a',{'b'}),frozenset('a'))
    def test_eviction_and_invalid_input(self):
        c=JournalCache({'a':{'b'},'b':set()},1,2,'sha')
        c.query('a');c.query('b')
        self.assertEqual(c.stats['evicted'],1)
        with self.assertRaises(ValueError):c.replace('a',{'x'})
        with self.assertRaises(ValueError):c.query('a',{'a'})
        self.assertEqual(c.query('a'),frozenset('ab'))
    def test_every_single_payload_bit(self):
        for checksum in ('crc','sha'):
            for pos in range(72):
                c=self.make(checksum=checksum);c.query('a')
                key=(c.ids['a'],0);data,tag=c.cache[key]
                changed=bytearray(data);changed[pos//8]^=1<<(pos%8)
                c.cache[key]=(bytes(changed),tag)
                self.assertEqual(c.query('a'),frozenset('ab'))
                self.assertEqual(c.stats['corrupt'],1)

    def test_key_transplant_and_recovery_before_edit(self):
        c=self.make();c.query('a');c.query('c')
        c.cache[(c.ids['a'],0)]=c.cache[(c.ids['c'],0)]
        self.assertEqual(c.query('a'),frozenset('ab'))
        self.assertEqual(c.stats['corrupt'],1)
        c.replace('b',{'d'});c.inject_journal()
        c.replace('d',{'c'})
        self.assertEqual(c.query('a'),frozenset('abcd'))
        self.assertEqual(c.stats['journal_corrupt'],1)

if __name__=='__main__':unittest.main()
