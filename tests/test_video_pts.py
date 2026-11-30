import unittest
from fractions import Fraction
from sagaastro.video_pts import timestamp,exact_time,milliseconds,PresentationMonitor

class PresentationTests(unittest.TestCase):
    def test_rational_and_variable(self):
        m=PresentationMonitor()
        for p in (-10,0,10,40):m.sample(timestamp(p,Fraction(1,1000)))
        r=m.report()
        self.assertEqual(r["status"],"VARIABLE_PTS_INTERVALS")
        self.assertEqual(r["min_interval_seconds"],[1,100])
        self.assertEqual(r["max_interval_seconds"],[3,100])
        self.assertIsNone(milliseconds(timestamp(-1,Fraction(1,1000))))
    def test_missing_repeat_reverse(self):
        m=PresentationMonitor()
        for p in (0,0,-1,None,10):m.sample(timestamp(p,Fraction(1,10)))
        r=m.report()
        self.assertEqual((r["missing"],r["repeated"],r["reversed"]),(1,1,1))
        self.assertEqual(r["status"],"MISSING_OR_NONMONOTONIC")
        with self.assertRaises(ValueError):exact_time(dict(pts=1,time_base_num=1,time_base_den=0))
