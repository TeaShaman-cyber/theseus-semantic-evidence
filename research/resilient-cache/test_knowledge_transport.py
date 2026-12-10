import unittest
from knowledge_transport import group_edges, expand_edges

class ProjectionTests(unittest.TestCase):
    def test_lossless_duplicates_and_empty_nodes(self):
        ids=['a','b','c']
        edges=[('a','x','r','g','p'),('a','x','r','g','p'),('a','x','q','g','p'),('c','z','r','h','q')]
        grouped=group_edges(ids,edges)
        self.assertEqual(grouped[1],('b',[],[],[],[]))
        self.assertEqual(expand_edges(grouped),edges)
    def test_reject_orphan_and_misaligned_columns(self):
        with self.assertRaises(ValueError): group_edges(['a'],[('b','x','r','g','p')])
        with self.assertRaises(ValueError): expand_edges([('a',['x'],[],['g'],['p'])])
    def test_reject_duplicate_node_identity(self):
        with self.assertRaises(ValueError): group_edges(['a','a'],[])
