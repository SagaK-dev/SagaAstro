import unittest
from sagaastro.evaluation import event_metrics

class EvaluationTests(unittest.TestCase):
    def test_duplicates_and_misses(self):
        r=event_metrics([(1,2),(10,11)],[(1,2),(1,2),(20,21)],reviewed_intervals=[(0,3600)])
        self.assertEqual((r["tp"],r["fp"],r["fn"]),(1,2,1))
        self.assertAlmostEqual(r["f1"],.4)
        self.assertEqual(r["false_positives_per_reviewed_hour"],2)
    def test_augmenting_path(self):
        r=event_metrics([(1,3),(2,4)],[(1,4),(1,2)],reviewed_intervals=[(0,10)],gate_iou=.3)
        self.assertEqual(r["tp"],2)
    def test_unknown_empty_denominators(self):
        r=event_metrics([],[],reviewed_intervals=[(0,10)])
        self.assertIsNone(r["precision"])
        self.assertIsNone(r["recall"])
        self.assertIsNone(r["f1"])
    def test_unreviewed_rejected(self):
        with self.assertRaises(ValueError): event_metrics([],[(5,6)],reviewed_intervals=[(0,4)])
    def test_overlap_rejected(self):
        with self.assertRaises(ValueError): event_metrics([],[],reviewed_intervals=[(0,4),(3,6)])
