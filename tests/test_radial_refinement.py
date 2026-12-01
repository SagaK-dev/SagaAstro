import unittest
from importlib.util import find_spec

@unittest.skipUnless(all(find_spec(x) for x in ("numpy","scipy")),"radial solver dependencies absent")
class RadialTests(unittest.TestCase):
    def fixture(self,k1=.035):
        from sagaastro.distortion import DistortedCamera
        from sagaastro.optics import Orientation,enu_to_horizontal
        from sagaastro.alignment import Correspondence
        import numpy as np
        w,h=640,480;f=460.;cx,cy=319.5,239.5
        truth=DistortedCamera(f,cx,cy,max_theta_deg=49,k1=k1)
        initial=DistortedCamera(455,cx,cy,max_theta_deg=85)
        o=Orientation(140,55,12);rotation=np.asarray(o.basis()).T
        xy=[(40,40),(100,70),(330,55),(590,40),(40,235),(230,160),(400,180),(580,240),(35,430),(220,420),(420,405),(595,435),(320,240),(530,320),(155,350),(490,90)]
        rows=[]
        for x,y in xy:
            a=enu_to_horizontal(rotation@np.asarray(truth.pixel_to_ray(x,y)))
            rows.append(Correspondence(x,y,a["azimuth_deg"],a["altitude_deg"]))
        return initial,rotation,rows[:12],rows[12:],w,h
    def test_recover_k1_and_focal(self):
        from sagaastro.radial_refinement import refine_radial
        for k in (.035,-.035):
            r=refine_radial(*self.fixture(k))
            self.assertEqual(r["diagnostic"],"WITHHELD_RESIDUAL_GATE_PASS",r)
            self.assertAlmostEqual(r["camera"]["k1"],k,places=4)
            self.assertAlmostEqual(r["camera"]["focal_px"],460,places=2)
            self.assertLess(r["holdout"]["rms_px"],.01)
    def test_zero_model_and_overlapping_holdout(self):
        from sagaastro.radial_refinement import refine_radial
        initial,rotation,train,hold,w,h=self.fixture(0.)
        r=refine_radial(initial,rotation,train,hold,w,h)
        self.assertNotEqual(r["diagnostic"],"WITHHELD_RESIDUAL_GATE_PASS")
        with self.assertRaises(ValueError):refine_radial(initial,rotation,train,hold+[train[0]],w,h)
    def test_bad_withheld_correspondence(self):
        from sagaastro.radial_refinement import refine_radial
        from dataclasses import replace
        initial,rotation,train,hold,w,h=self.fixture()
        hold[0]=replace(hold[0],x=hold[0].x+12)
        self.assertNotEqual(refine_radial(initial,rotation,train,hold,w,h)["diagnostic"],"WITHHELD_RESIDUAL_GATE_PASS")
