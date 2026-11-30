import unittest
from importlib.util import find_spec
from sagaastro.astronomy import time_quantities,icrs_to_horizontal,horizontal_to_icrs,angular_distance_deg

@unittest.skipUnless(find_spec("astropy"),"optional astronomy dependencies absent")
class AstronomyTests(unittest.TestCase):
    def test_julian_day_and_sidereal(self):
        result=time_quantities("2000-01-01T12:00:00+00:00",0)
        self.assertAlmostEqual(result["jd_utc"],2451545.,places=8)
        # Known approximate J2000 Greenwich mean sidereal angle; UT1 differs
        # from UTC by < 1 s at this epoch. This is a coarse sanity check.
        self.assertAlmostEqual(result["local_mean_sidereal_deg"],280.46061837,delta=.01)
        self.assertEqual(result["iers_source"],"BUNDLED_IERS_B")
        self.assertEqual(len(result["iers_sha256"]),64)
    def test_site_longitude(self):
        a=time_quantities("2020-01-01T00:00:00Z",0)
        b=time_quantities("2020-01-01T00:00:00Z",30)
        self.assertAlmostEqual((b["local_mean_sidereal_deg"]-a["local_mean_sidereal_deg"])%360,30,places=5)
    def test_coordinate_roundtrip(self):
        args=("2020-01-01T00:00:00Z",35,138,10)
        h=icrs_to_horizontal(100,20,*args)
        eq=horizontal_to_icrs(h["azimuth_deg"],h["altitude_deg"],*args)
        self.assertLess(angular_distance_deg(100,20,eq["ra_deg"],eq["dec_deg"]),.00001)
        self.assertEqual(h["classification"],"PREDICTED")
    def test_angular_reference_cases(self):
        self.assertAlmostEqual(angular_distance_deg(0,0,90,0),90)
        self.assertAlmostEqual(angular_distance_deg(0,0,180,0),180)
        self.assertAlmostEqual(angular_distance_deg(359,0,1,0),2)
    def test_reject_naive_and_outside_table(self):
        with self.assertRaises(ValueError): time_quantities("2020-01-01T00:00:00",0)
        with self.assertRaises(ValueError): time_quantities("2030-01-01T00:00:00Z",0)
    def test_invalid_site(self):
        with self.assertRaises(ValueError): icrs_to_horizontal(0,0,"2020-01-01T00:00:00Z",91,0,0)
