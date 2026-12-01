import unittest
from sagaastro.classification_evaluation import metrics

class EvaluationTests(unittest.TestCase):
    def test_abstention_and_unknown_truth(self):
        p={1:"METEOR_CANDIDATE",2:"UNKNOWN",3:"SATELLITE_CANDIDATE",4:"AIRCRAFT_CANDIDATE"}
        t={1:"METEOR_CANDIDATE",2:"METEOR_CANDIDATE",3:"AIRCRAFT_CANDIDATE",4:"UNKNOWN"}
        r=metrics(p,t)
        self.assertEqual(r["known_truth_tracks"],3);self.assertEqual(r["unknown_truth_tracks"],1)
        self.assertAlmostEqual(r["coverage"],2/3)
        self.assertAlmostEqual(r["agreement_all_known"],1/3)
        self.assertEqual(r["agreement_when_decided"],.5)
        self.assertEqual(r["per_class"]["METEOR_CANDIDATE"]["recall"],.5)
        self.assertEqual(r["per_class"]["SATELLITE_CANDIDATE"]["fp"],1)
        self.assertIsNone(r["event_detection_recall"])
    def test_exact_coverage(self):
        with self.assertRaises(ValueError):metrics({1:"UNKNOWN"},{})
        with self.assertRaises(ValueError):metrics({1:"UNKNOWN"},{1:"METEOR"})
        self.assertIsNone(metrics({1:"UNKNOWN"},{1:"UNKNOWN"})["coverage"])
