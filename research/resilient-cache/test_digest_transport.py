import unittest
from stream_transport import scan
from digest_transport import verify_digest

class DigestTests(unittest.TestCase):
    def test_exact_receipt_and_oracle(self):
        rows=[('a',[]),('b',[None,'я','']),('b',[None,'я',''])]
        expected=scan(rows)
        for oracle in (None,iter(rows)):
            self.assertEqual(verify_digest(iter(rows),expected,('VARCHAR','VARCHAR[]'),65536,oracle=oracle),expected)
    def test_count_content_and_order_errors(self):
        rows=[('a',),('b',),('b',)]
        for bad in (rows[:-1],rows+rows[-1:],list(reversed(rows)),[('a',),('b',),('c',)]):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                verify_digest(iter(bad),scan(rows),('VARCHAR',),96)
    def test_oracle_cannot_be_bypassed_by_matching_digest(self):
        with self.assertRaises(ValueError):verify_digest(iter([('a',)]),scan([('a',)]),('VARCHAR',),96,oracle=iter([('b',)]))
    def test_schema_type_and_byte_cap(self):
        for rows,types,cap in [([(3,)],('VARCHAR',),96),([('a','b')],('VARCHAR',),96),([('я'*20,)],('VARCHAR',),96)]:
            with self.subTest(rows=rows),self.assertRaises(ValueError):verify_digest(iter(rows),scan(rows),types,cap)
    def test_empty_and_exact_byte_boundary(self):
        self.assertEqual(verify_digest(iter(()),scan([]),('VARCHAR',),96),scan([]))
        rows=[('x'*10,)];self.assertEqual(verify_digest(iter(rows),scan(rows),('VARCHAR',),14),scan(rows))
        with self.assertRaises(ValueError):verify_digest(iter(rows),scan(rows),('VARCHAR',),13)
