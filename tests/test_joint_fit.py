import unittest
from importlib.util import find_spec
from sagaastro.joint_fit import fit_joint
from sagaastro.distortion import DistortedCamera
from sagaastro.optics import Orientation,enu_to_horizontal
from sagaastro.alignment import Correspondence

@unittest.skipUnless(find_spec("numpy") and find_spec("scipy"),"astronomy dependencies absent")
class JointTests(unittest.TestCase):
    def setUp(self):
        import numpy as np
        self.truth=DistortedCamera(420,320,240,max_theta_deg=45,k1=.01)
        self.initial=DistortedCamera(400,315,245,max_theta_deg=45,k1=.01)
        self.orientation=Orientation(130,35,8)
        self.rotation=np.asarray(Orientation(131,34,9).basis()).T
        def point(x,y):
            h=enu_to_horizontal(self.orientation.camera_to_enu(self.truth.pixel_to_ray(x,y)))
            return Correspondence(x,y,h["azimuth_deg"],h["altitude_deg"])
        self.train=[point(x,y) for x in (80,200,400,560) for y in (60,240,420)]
        self.hold=[point(x,y) for x,y in ((140,100),(500,330),(300,360),(410,130))]
    def test_joint(self):
        r=fit_joint(self.initial,self.rotation,self.train,self.hold)
        self.assertEqual(r["diagnostic"],"WITHHELD_RESIDUAL_GATE_PASS")
        self.assertAlmostEqual(r["camera"]["focal_px"],420,places=3)
        self.assertAlmostEqual(r["camera"]["cx"],320,places=3)
        self.assertLess(r["holdout"]["rms_px"],1e-3)
        self.assertEqual(r["calibration_state"],"NOT_ESTABLISHED")
    def test_holdout_wrong(self):
        from dataclasses import replace
        h=list(self.hold);h[0]=replace(h[0],x=h[0].x+20)
        r=fit_joint(self.initial,self.rotation,self.train,h)
        self.assertEqual(r["diagnostic"],"WITHHELD_RESIDUAL_GATE_FAIL")
        self.assertAlmostEqual(r["camera"]["focal_px"],420,places=3)
    def test_overlap(self):
        with self.assertRaises(ValueError):fit_joint(self.initial,self.rotation,self.train,self.hold+[self.train[0]])
