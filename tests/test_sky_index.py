import unittest
from importlib.util import find_spec
from sagaastro.sky_index import build_index,solve_index
from sagaastro.optics import IdealCamera,Orientation,enu_to_horizontal
from sagaastro.stars import PointSource

@unittest.skipUnless(find_spec("scipy") and find_spec("numpy"),"scipy/numpy absent")
class IndexTests(unittest.TestCase):
    def setUp(self):
        self.camera=IdealCamera(250,100,100)
        o=Orientation(155,40,20)
        self.sources=[];self.rows=[]
        for i,(x,y) in enumerate([(15,25),(62,77),(105,38),(147,113),(73,140),(117,92)]):
            self.sources.append(PointSource(x,y,5,100,50,1,0,False))
            h=enu_to_horizontal(o.camera_to_enu(self.camera.pixel_to_ray(x,y)))
            self.rows.append(dict(id=str(i),azimuth_deg=h["azimuth_deg"],altitude_deg=h["altitude_deg"]))
        for i in range(60):
            self.rows.append(dict(id="extra"+str(i),azimuth_deg=i*6.,altitude_deg=-50.))
    def test_wider_catalog(self):
        index=build_index(self.rows)
        r=solve_index(index,self.camera,self.sources)
        self.assertEqual(r["status"],"HYPOTHESIS_ONLY")
        self.assertEqual(len(r["best"]["associations"]),6)
        self.assertEqual(r["calibration_state"],"NOT_ESTABLISHED")
    def test_index_budget(self):
        with self.assertRaises(ValueError):build_index(self.rows,max_triangles=1)
    def test_search_budget(self):
        self.assertEqual(solve_index(build_index(self.rows),self.camera,self.sources,max_hypotheses=1)["status"],"SEARCH_LIMIT")
