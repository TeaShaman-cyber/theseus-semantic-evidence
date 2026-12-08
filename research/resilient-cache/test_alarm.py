import unittest
from alarm import AlarmLease

class AlarmTests(unittest.TestCase):
    def test_alarm_suspends_without_claiming_winner(self):
        l=AlarmLease(8,100)
        self.assertEqual(l.choose(True),'direct')
        self.assertTrue(l.observe_cost('direct',201))
        self.assertEqual(l.remaining,0)
        self.assertEqual(l.choose(True),'journal')
        self.assertTrue(l.due)
        self.assertEqual(len(l.history),0)
    def test_normal_cost_and_fallback(self):
        l=AlarmLease(8,100)
        self.assertFalse(l.observe_cost('journal',1000))
        self.assertEqual(l.remaining,8)
        l.choose(True)
        self.assertFalse(l.observe_cost('direct',200))
        self.assertEqual(l.remaining,7)
if __name__=='__main__':unittest.main()
