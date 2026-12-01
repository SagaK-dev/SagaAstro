import unittest
from importlib.util import find_spec
from sagaastro.stars import PointSource
from sagaastro.matching import PredictedPoint,associate,project_catalog,robust_attitude
from sagaastro.optics import IdealCamera,Orientation,enu_to_horizontal
from sagaastro.alignment import Correspondence

def s(x,y=0,sat=False): return PointSource(x,y,4,100,50,1,0,sat)
def p(key,x,y=0): return PredictedPoint(key,x,y,0,0)

class MatchingTests(unittest.TestCase):
    def test_unique_and_ambiguous(self):
        r=associate([s(0),s(20),s(21)],[p("a",1),p("b",20)],3)
        self.assertEqual([m["catalog_id"] for m in r["matches"]],["a"])
        self.assertEqual(r["ambiguous_sources"],2)
        self.assertEqual(r["identification_status"],"NOT_ESTABLISHED")
    def test_saturated_excluded(self):
        self.assertEqual(associate([s(0,sat=True)],[p("a",0)])["matches"],[])
    def test_project(self):
        c=IdealCamera(100,50,50)
        rows=project_catalog(c,Orientation(0,0),[dict(id="a",azimuth_deg=0,altitude_deg=0),
                                                dict(id="b",azimuth_deg=180,altitude_deg=0)],100,100)
        self.assertEqual(len(rows),1)
        self.assertAlmostEqual(rows[0].x,50)

@unittest.skipUnless(find_spec("numpy"),"numpy absent")
class RobustTests(unittest.TestCase):
    def test_outlier(self):
        c=IdealCamera(100,50,50)
        o=Orientation(110,20,10)
        points=[]
        for x,y in [(20,20),(80,20),(20,80),(80,80),(40,60),(60,40)]:
            h=enu_to_horizontal(o.camera_to_enu(c.pixel_to_ray(x,y)))
            points.append(Correspondence(x,y,h["azimuth_deg"],h["altitude_deg"]))
        points.append(Correspondence(55,55,300,0))
        r=robust_attitude(c,points)
        self.assertEqual(r["inlier_indices"],list(range(6)))
        self.assertEqual(r["outlier_indices"],[6])
        self.assertEqual(r["calibration_state"],"NOT_ESTABLISHED")
