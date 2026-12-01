import unittest
from importlib.util import find_spec
from sagaastro.optics import IdealCamera,Orientation,enu_to_horizontal
from sagaastro.alignment import Correspondence,fit_attitude,project_fitted_direction

@unittest.skipUnless(find_spec("numpy"),"optional numerical dependencies absent")
class AlignmentTests(unittest.TestCase):
    def setUp(self):
        self.camera=IdealCamera(100,50,50)
        self.orientation=Orientation(120,30,12)
        def c(x,y):
            h=enu_to_horizontal(self.orientation.camera_to_enu(self.camera.pixel_to_ray(x,y)))
            return Correspondence(x,y,h["azimuth_deg"],h["altitude_deg"])
        self.train=[c(20,20),c(80,25),c(55,80),c(35,60)]
        self.hold=[c(40,40),c(70,65)]
    def test_recover_known_rotation(self):
        r=fit_attitude(self.camera,self.train,self.hold)
        self.assertEqual(r["diagnostic"],"WITHHELD_RESIDUAL_GATE_PASS")
        self.assertAlmostEqual(r["determinant"],1)
        self.assertLess(r["holdout"]["max_deg"],1e-10)
        self.assertEqual(r["calibration_state"],"NOT_ESTABLISHED")
        h=project_fitted_direction(self.camera,r["rotation_camera_to_enu"],50,50)
        self.assertAlmostEqual(h["azimuth_deg"],120)
        self.assertAlmostEqual(h["altitude_deg"],30)
    def test_wrong_withheld_data_fails(self):
        b=self.hold[0]
        bad=[Correspondence(b.x,b.y,(b.azimuth_deg+30)%360,b.altitude_deg),self.hold[1]]
        r=fit_attitude(self.camera,self.train,bad)
        self.assertEqual(r["diagnostic"],"WITHHELD_RESIDUAL_GATE_FAIL")
        self.assertLess(r["training"]["max_deg"],1e-10)
    def test_overlap_rejected(self):
        with self.assertRaises(ValueError):
            fit_attitude(self.camera,self.train,[self.train[0],self.hold[1]])
    def test_parallel_directions_rejected(self):
        wrong=[Correspondence(c.x,c.y,0,0) for c in self.train]
        with self.assertRaises(ValueError): fit_attitude(self.camera,wrong,self.hold)
    def test_reflection_rejected(self):
        with self.assertRaises(ValueError):
            project_fitted_direction(self.camera,[[1,0,0],[0,1,0],[0,0,-1]],50,50)
