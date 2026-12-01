import unittest
from importlib.util import find_spec
from sagaastro.distortion import DistortedCamera
from sagaastro.optics import enu_to_horizontal
from sagaastro.alignment import Correspondence
from sagaastro.intrinsics import fit_intrinsics

@unittest.skipUnless(find_spec("scipy") and find_spec("numpy"),"optional scipy/numpy absent")
class IntrinsicsTests(unittest.TestCase):
    def test_fixed_attitude_fit(self):
        actual=DistortedCamera(220,105,98,"pinhole",45,.04,.012,.002,-.003)
        initial=DistortedCamera(200,100,100,"pinhole",45)
        def c(x,y):
            p=actual.ray_to_pixel((x,y,1))
            h=enu_to_horizontal((x,y,1))
            return Correspondence(*p,h["azimuth_deg"],h["altitude_deg"])
        train=[c(x,y) for x in (-.5,-.2,.1,.4) for y in (-.4,-.1,.2,.5)]
        hold=[c(-.31,.21),c(.33,-.24),c(.12,.55)]
        r=fit_intrinsics(initial,[[1,0,0],[0,1,0],[0,0,1]],train,hold)
        self.assertLess(r["holdout"]["rms_px"],.001)
        self.assertAlmostEqual(r["camera"]["focal_px"],220,places=3)
        self.assertEqual(r["calibration_state"],"NOT_ESTABLISHED")
    def test_overlap(self):
        c=Correspondence(1,2,90,45)
        with self.assertRaises(ValueError):
            fit_intrinsics(DistortedCamera(100,0,0),[[1,0,0],[0,1,0],[0,0,1]],[c]*8,[c]*3)
