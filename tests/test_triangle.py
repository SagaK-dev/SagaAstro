import unittest
from importlib.util import find_spec
from sagaastro.optics import IdealCamera,Orientation,enu_to_horizontal
from sagaastro.stars import PointSource
from sagaastro.triangle import triangle_seed

@unittest.skipUnless(find_spec("numpy"),"numpy absent")
class TriangleTests(unittest.TestCase):
    def setUp(self):
        self.c=IdealCamera(150,80,80)
        o=Orientation(150,35,23)
        self.sources=[];self.catalog=[]
        for i,(x,y) in enumerate([(10,25),(42,77),(105,38),(147,113),(73,140),(117,92)]):
            self.sources.append(PointSource(x,y,5,100,50,1,0,False))
            h=enu_to_horizontal(o.camera_to_enu(self.c.pixel_to_ray(x,y)))
            self.catalog.append(dict(id=str(i),azimuth_deg=h["azimuth_deg"],altitude_deg=h["altitude_deg"]))
        self.catalog.extend([dict(id="extra1",azimuth_deg=15,altitude_deg=10),
                             dict(id="extra2",azimuth_deg=295,altitude_deg=55)])
        self.catalog.reverse()
    def test_hypothesis(self):
        r=triangle_seed(self.c,self.sources,self.catalog)
        self.assertEqual(r["status"],"HYPOTHESIS_ONLY")
        self.assertEqual(len(r["best"]["associations"]),6)
        self.assertEqual(r["calibration_state"],"NOT_ESTABLISHED")
        self.assertEqual(r["holdout_status"],"NOT_RUN")
    def test_budget(self):
        r=triangle_seed(self.c,self.sources,self.catalog,max_hypotheses=1)
        self.assertEqual(r["status"],"SEARCH_LIMIT")
        self.assertIsNone(r["best"])
    def test_invalid_limits(self):
        with self.assertRaises(ValueError): triangle_seed(self.c,self.sources[:2],self.catalog)

    def test_original_source_index(self):
        saturated=PointSource(80,80,5,255,255,1,0,True)
        r=triangle_seed(self.c,[saturated]+self.sources,self.catalog)
        self.assertEqual(r["status"],"HYPOTHESIS_ONLY")
        self.assertEqual(sorted(a["source_index"] for a in r["best"]["associations"]),list(range(1,7)))
