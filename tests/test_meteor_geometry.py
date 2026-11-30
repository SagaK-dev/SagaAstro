import unittest,tempfile,json,hashlib
from pathlib import Path
from importlib.util import find_spec
from sagaastro.optics import horizontal_to_enu
from sagaastro.meteor_geometry import fit_great_circle,radiant_geometry
from sagaastro.showers import Shower,active_showers,in_window,load_showers,COLUMNS,FRAME,SOLAR_FRAME

@unittest.skipUnless(find_spec("numpy"),"numpy absent")
class GeometryTests(unittest.TestCase):
    def test_track_and_direction(self):
        r=fit_great_circle([horizontal_to_enu(a,0) for a in (350,355,0,5)])
        self.assertAlmostEqual(r["span_deg"],15)
        self.assertLess(r["cross_track_rms_deg"],1e-10)
        self.assertEqual(radiant_geometry(r,340,0)["status"],"GEOMETRIC_CANDIDATE")
        self.assertEqual(radiant_geometry(r,10,0)["status"],"GEOMETRIC_GATE_FAIL")
        self.assertEqual(radiant_geometry(r,340,20)["status"],"GEOMETRIC_GATE_FAIL")
        self.assertIsNone(r["physical_velocity_km_s"])
    def test_reverse(self):
        r=fit_great_circle([horizontal_to_enu(a,0) for a in (10,5,0)])
        self.assertEqual(radiant_geometry(r,20,0)["status"],"GEOMETRIC_CANDIDATE")
    def test_ambiguous(self):
        r=fit_great_circle([horizontal_to_enu(a,0) for a in (0,10,5,15)])
        self.assertEqual(r["diagnostic"],"GEOMETRY_GATE_FAIL")
    def test_degenerate(self):
        with self.assertRaises(ValueError): fit_great_circle([(1,0,0)]*3)

class ShowerTests(unittest.TestCase):
    def test_wrap_and_drift(self):
        self.assertTrue(in_window(2,350,10))
        self.assertFalse(in_window(180,350,10))
        s=Shower("x","synthetic",350,10,358,359,20,1,.2)
        r=active_showers([s],2)[0]
        self.assertAlmostEqual(r["geocentric_ra_deg"],3)
        self.assertAlmostEqual(r["geocentric_dec_deg"],20.8)
        self.assertEqual(r["comparison_status"],"APPARENT_RADIANT_REQUIRED")
    def test_unknown_drift(self):
        s=Shower("x","synthetic",10,20,15,30,20,None,None)
        self.assertIsNone(active_showers([s],15)[0]["geocentric_ra_deg"])
    def test_load(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"data.csv";m=Path(d)/"manifest.json"
            data=(",".join(COLUMNS)+"\nx,synthetic,350,10,358,359,20,1,0.2\n").encode()
            p.write_bytes(data)
            m.write_text(json.dumps(dict(name="test",version="1",source_url="synthetic",license="fixture",frame=FRAME,solar_frame=SOLAR_FRAME,sha256=hashlib.sha256(data).hexdigest())))
            self.assertEqual(load_showers(p,m)[0][0].id,"x")
            p.write_bytes(data+b"\n")
            with self.assertRaises(ValueError): load_showers(p,m)
