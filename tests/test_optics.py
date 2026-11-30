import unittest
from math import sqrt,pi
from sagaastro.optics import IdealCamera,Orientation,horizontal_to_enu,enu_to_horizontal

class OpticsTests(unittest.TestCase):
    def test_pinhole_45(self):
        c=IdealCamera(100,20,30)
        self.assertAlmostEqual(c.ray_to_pixel((1,0,1))[0],120)
        self.assertEqual(c.ray_to_pixel((0,0,1)),(20,30))
        self.assertIsNone(c.ray_to_pixel((0,0,-1)))
    def test_equidistant_90(self):
        c=IdealCamera(100,0,0,"equidistant",120)
        self.assertAlmostEqual(c.ray_to_pixel((1,0,0))[0],50*pi)
    def test_roundtrips(self):
        for projection in ("pinhole","equidistant"):
            c=IdealCamera(100,20,30,projection)
            for x,y in ((20,30),(70,45),(-10,20)):
                xx,yy=c.ray_to_pixel(c.pixel_to_ray(x,y))
                self.assertAlmostEqual(xx,x)
                self.assertAlmostEqual(yy,y)
    def test_cardinal_orientation(self):
        for az in (0,90,180,270):
            o=Orientation(az,0)
            h=enu_to_horizontal(o.camera_to_enu((0,0,1)))
            self.assertAlmostEqual(h["azimuth_deg"],az)
            self.assertAlmostEqual(h["altitude_deg"],0)
    def test_north_up_and_roll(self):
        o=Orientation(0,0)
        for actual,want in zip(o.camera_to_enu((1,0,0)),(1,0,0)):
            self.assertAlmostEqual(actual,want)
        for actual,want in zip(o.camera_to_enu((0,1,0)),(0,0,-1)):
            self.assertAlmostEqual(actual,want)
        for actual,want in zip(Orientation(0,0,90).camera_to_enu((1,0,0)),(0,0,-1)):
            self.assertAlmostEqual(actual,want)
    def test_zenith_undefined(self):
        self.assertIsNone(enu_to_horizontal((0,0,1))["azimuth_deg"])
    def test_orientation_inverse(self):
        o=Orientation(135,50,17)
        v=(1/sqrt(3),)*3
        for actual,want in zip(o.enu_to_camera(o.camera_to_enu(v)),v):
            self.assertAlmostEqual(actual,want)
    def test_invalid_domain(self):
        with self.assertRaises(ValueError): IdealCamera(100,0,0,"pinhole",90)
        with self.assertRaises(ValueError): Orientation(0,100)
