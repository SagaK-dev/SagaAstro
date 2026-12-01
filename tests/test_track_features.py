import unittest
from sagaastro.track_features import summarize_features

class FeatureTests(unittest.TestCase):
    def test_straight(self):
        r=summarize_features([1,2,4],[(0,0),(1,0),(3,0)],[dict(length_px=2,linearity=1,peak_difference=100)]*3)
        self.assertEqual(r["path_straightness"],1)
        self.assertEqual(r["missing_between"],1)
        self.assertIsNone(r["probability"])
    def test_reversal(self):
        r=summarize_features([0,1,2],[(0,0),(1,0),(0,0)],[dict(length_px=0,linearity=None,peak_difference=1)]*3)
        self.assertEqual(r["path_straightness"],0)
    def test_stationary(self):
        r=summarize_features([0],[(0,0)],[dict(length_px=0,linearity=None,peak_difference=1)])
        self.assertIsNone(r["path_straightness"])
