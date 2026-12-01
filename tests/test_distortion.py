import unittest
from sagaastro.distortion import DistortedCamera

class DistortionTests(unittest.TestCase):
    def test_brown_reference(self):
        c=DistortedCamera(100,10,20,"pinhole",45,.05,.01,.002,-.003)
        x,y=.3,.4
        r2=.25
        s=1+.05*r2+.01*r2*r2
        px,py=c.ray_to_pixel((x,y,1))
        self.assertAlmostEqual(px,10+100*(x*s+2*.002*x*y-.003*(r2+2*x*x)))
        self.assertAlmostEqual(py,20+100*(y*s+.002*(r2+2*y*y)-2*.003*x*y))
    def test_roundtrip(self):
        for model in (DistortedCamera(100,20,30,"pinhole",45,.03,.01,.002,-.003),
                      DistortedCamera(100,20,30,"equidistant",70,.03,.01)):
            for ray in [(0,0,1),(.2,.3,1),(-.4,.1,1)]:
                p=model.ray_to_pixel(ray)
                q=model.ray_to_pixel(model.pixel_to_ray(*p))
                for a,b in zip(p,q): self.assertAlmostEqual(a,b,places=7)
    def test_domain_rejected(self):
        with self.assertRaises(ValueError): DistortedCamera(100,0,0,"pinhole",80,.5)
        with self.assertRaises(ValueError): DistortedCamera(100,0,0,"equidistant",70,0,0,.01)
        self.assertIsNone(DistortedCamera(100,0,0,"pinhole",45).pixel_to_ray(1000,1000))
