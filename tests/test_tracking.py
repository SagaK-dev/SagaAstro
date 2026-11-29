import unittest
from sagaastro.detection import Blob
from sagaastro.tracking import Tracker

def b(x,y=0): return Blob(x,y,3,2,1,100)

class TrackerTests(unittest.TestCase):
    def test_unique(self):
        t=Tracker(max_step_px=5)
        a=t.step(0,[b(0),b(50)])
        z=t.step(1,[b(3),b(47)])
        self.assertEqual([x["track_id"] for x in a["assignments"]],[x["track_id"] for x in z["assignments"]])
        self.assertEqual(t.finish()[0]["path_px"],3)
    def test_ambiguous(self):
        t=Tracker(max_step_px=5)
        t.step(0,[b(0),b(8)])
        r=t.step(1,[b(4)])
        self.assertTrue(r["ambiguous"])
        self.assertEqual(len(r["finished"]),2)
        self.assertEqual(r["assignments"][0]["status"],"NEW_AFTER_AMBIGUITY")
    def test_gap(self):
        t=Tracker(max_gap=0)
        t.step(0,[b(0)])
        self.assertEqual(t.step(2,[b(0)])["finished"][0]["closure"],"GAP_EXCEEDED")
        self.assertEqual(t.step(3,[b(0)],discontinuity=True)["finished"][0]["closure"],"FRAME_DISCONTINUITY")
    def test_single(self):
        t=Tracker()
        t.step(0,[b(0)])
        self.assertEqual(t.finish()[0]["observations"],1)
    def test_limit(self):
        self.assertEqual(Tracker(max_tracks=1).step(0,[b(0),b(1)])["unlinked_components"],2)
    def test_nonmonotonic(self):
        t=Tracker()
        t.step(0,[])
        with self.assertRaises(ValueError): t.step(0,[])
