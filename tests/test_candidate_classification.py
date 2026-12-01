import unittest
from fractions import Fraction
from sagaastro.candidate_classification import classify_track
from sagaastro.video_pts import timestamp

def track(n,step,*,length=20,peaks=None,points=None):
    return [dict(index=i,presentation_timestamp=timestamp(i*step,Fraction(1,1000)),
        blob=dict(x=points[i][0] if points else i*4,y=points[i][1] if points else 10,pixels=10,length_px=length,
            linearity=.98,peak_difference=peaks[i] if peaks else 100)) for i in range(n)]

class CandidateTests(unittest.TestCase):
    def test_rules(self):
        def classify(t):return classify_track(t,"GAP_EXCEEDED",pts_authorized=True)
        self.assertEqual(classify(track(5,100))["candidate"],"METEOR_CANDIDATE")
        self.assertEqual(classify(track(9,500,length=3))["candidate"],"SATELLITE_CANDIDATE")
        self.assertEqual(classify(track(9,500,length=3,peaks=[30,120,30,120,30,120,30,120,30]))["candidate"],"AIRCRAFT_CANDIDATE")
        self.assertEqual(classify(track(5,100,peaks=[30,120,30,120,30],points=[(0,0),(8,0),(8,8),(0,8),(0,0)]))["candidate"],"INSECT_CANDIDATE")
    def test_abstention(self):
        a=track(5,100)
        self.assertEqual(classify_track(a,"GAP_EXCEEDED")["candidate"],"UNKNOWN")
        self.assertEqual(classify_track(a,"SESSION_ENDED",pts_authorized=True)["candidate"],"UNKNOWN")
        self.assertEqual(classify_track(a,"GAP_EXCEEDED",pts_authorized=True,context_unresolved=True)["candidate"],"UNKNOWN")
        a[2]["presentation_timestamp"]=a[1]["presentation_timestamp"]
        r=classify_track(a,"GAP_EXCEEDED",pts_authorized=True)
        self.assertIn("NO_STRICT_PRESENTATION_TIME",r["abstention_reasons"])
        self.assertIsNone(r["probability"])
    def test_gap_and_no_match(self):
        a=track(5,100);a[-1]["index"]+=1
        self.assertIn("FRAME_GAPS",classify_track(a,"GAP_EXCEEDED",pts_authorized=True)["abstention_reasons"])
        r=classify_track(track(5,100,length=3),"GAP_EXCEEDED",pts_authorized=True)
        self.assertEqual(r["candidate"],"UNKNOWN")
        self.assertIn("NO_UNIQUE_RULE_MATCH",r["abstention_reasons"])
