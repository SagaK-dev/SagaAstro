import unittest,tempfile,json,hashlib
from pathlib import Path
from importlib.util import find_spec
from sagaastro.config import defaults
from sagaastro.live_sky import load_live_sky,HOST,PTS
from sagaastro.video_pts import timestamp
from fractions import Fraction

def fixture(root,basis=PTS):
    data=b"id,ra_deg,dec_deg,magnitude\nfixture,120,30,1\n"
    digest=hashlib.sha256(data).hexdigest()
    (root/"stars.csv").write_bytes(data)
    (root/"manifest.json").write_text(json.dumps(dict(name="fixture",version="1",source_url="fixture",license="fixture",frame="ICRS",epoch="J2000.0",sha256=digest)))
    (root/"model.json").write_text(json.dumps(dict(camera=dict(focal_px=80,cx=64,cy=48),orientation=dict(azimuth_deg=120,altitude_deg=40))))
    (root/"labels.json").write_text(json.dumps(dict(format_version=1,catalog_sha256=digest,source="fixture",license="fixture",names={"fixture":"Fixture"},segments=[])))
    cfg=defaults();cfg["site"].update(latitude_deg=35.,longitude_deg=138.,elevation_m=0.)
    snap=dict(profile_id="fixture",revision=1,config=cfg)
    obj=dict(format_version=1,fixed_geometry_acknowledged=True,width_px=128,height_px=96,catalog="stars.csv",manifest="manifest.json",
        model="model.json",labels="labels.json",gaia=False,bodies=["moon","mars"],allow_prediction=False,time_basis=basis,anchor_utc="2020-01-01T00:00:00Z" if basis==PTS else None)
    p=root/"sky.json";p.write_text(json.dumps(obj))
    return p,snap,obj

class ConfigTests(unittest.TestCase):
    def test_time_and_paths(self):
        with tempfile.TemporaryDirectory() as d:
            p,s,obj=fixture(Path(d))
            with self.assertRaises(ValueError):load_live_sky(p,s,live=False,decoder="opencv")
            with self.assertRaises(ValueError):load_live_sky(p,s,live=True,decoder="opencv")
            obj["catalog"]="../outside";p.write_text(json.dumps(obj))
            with self.assertRaises(ValueError):load_live_sky(p,s,live=False,decoder="pyav")
    def test_geometry_missing_and_reversal(self):
        with tempfile.TemporaryDirectory() as d:
            p,s,_=fixture(Path(d));sky=load_live_sky(p,s,live=False,decoder="pyav")
            row=dict(generation=0,presentation_timestamp=None)
            self.assertEqual(sky.for_frame(row,(96,128,3))[1]["status"],"MISSING_PRESENTATION_TIMESTAMP")
            self.assertEqual(sky.for_frame(row,(97,128,3))[1]["status"],"GEOMETRY_CHANGED_RESTART_REQUIRED")
            self.assertEqual(sky.for_frame(row,(96,128,3))[1]["status"],"GEOMETRY_CHANGED_RESTART_REQUIRED")

@unittest.skipUnless(find_spec("astropy") and find_spec("numpy"),"astronomy dependencies absent")
class PredictionTests(unittest.TestCase):
    def test_actual_prediction_cache_and_reversal(self):
        with tempfile.TemporaryDirectory() as d:
            p,s,_=fixture(Path(d));sky=load_live_sky(p,s,live=False,decoder="pyav")
            def row(t,g=0):return dict(generation=g,presentation_timestamp=timestamp(t,Fraction(1,10)))
            a,r=sky.for_frame(row(5),(96,128,3))
            self.assertIsNotNone(a,r)
            self.assertEqual(r["frame_utc"],"2020-01-01T00:00:00.500000+00:00")
            self.assertEqual(len(a["solar_system"]),2)
            self.assertEqual(a["detected_points"],[])
            b,r=sky.for_frame(row(15),(96,128,3));self.assertIs(a,b);self.assertEqual(r["cache_age_s"],1.)
            c,r=sky.for_frame(row(30),(96,128,3));self.assertIsNot(a,c);self.assertEqual(sky.calculations,2)
            self.assertEqual(sky.for_frame(row(29),(96,128,3))[1]["status"],"TIME_REVERSED_RESTART_REQUIRED")
            self.assertEqual(sky.for_frame(row(40),(96,128,3))[1]["status"],"TIME_REVERSED_RESTART_REQUIRED")

    def test_guard_detects_replaced_frame_fault(self):
        with tempfile.TemporaryDirectory() as d:
            p,s,_=fixture(Path(d));sky=load_live_sky(p,s,live=False,decoder="pyav")
            def row(t):return dict(generation=0,presentation_timestamp=timestamp(t,Fraction(1,1000)))
            self.assertIsNone(sky.guard(row(10),(96,128,3))[0])
            # The invalid intermediate frame need not be rendered.
            self.assertEqual(sky.guard(row(9),(96,128,3))[0],"TIME_REVERSED_RESTART_REQUIRED")
            checked=sky.guard(row(11),(96,128,3))
            display,status=sky.for_frame(row(11),(96,128,3),checked=checked)
            self.assertIsNone(display);self.assertEqual(status["status"],"TIME_REVERSED_RESTART_REQUIRED")

    def test_host_preflight_and_offline_failure(self):
        from sagaastro.live_sky_check import check_config
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            p,s,_=fixture(Path(d),basis=HOST)
            r=check_config(p,s,camera=True,utc="2020-01-01T09:00:00+09:00")
            self.assertEqual(r["status"],"PREDICTED_FIXED_PRIOR_NOT_CALIBRATED")
            self.assertEqual(r["prediction"]["frame_utc"],"2020-01-01T00:00:00+00:00")
            self.assertEqual(r["scope"],"HYPOTHETICAL_TIME_NO_CAMERA_OR_SESSION")
            with self.assertRaises(ValueError):check_config(p,s,camera=True)
            with patch("sagaastro.catalog.predict",side_effect=ValueError("fixture EOP failure")):
                r=check_config(p,s,camera=True,utc="2020-01-01T00:00:00Z")
            self.assertEqual(r["status"],"OFFLINE_PREDICTION_UNAVAILABLE")
            self.assertIsNone(r["predicted_count"])
    def test_recorded_preflight_repeat_and_generation(self):
        from sagaastro.live_sky_check import check_config
        with tempfile.TemporaryDirectory() as d:
            p,s,_=fixture(Path(d))
            stamp=timestamp(5,Fraction(1,10))
            r=check_config(p,s,stamp=stamp)
            self.assertEqual(r["prediction"]["frame_utc"],"2020-01-01T00:00:00.500000+00:00")
            sky=load_live_sky(p,s,live=False,decoder="pyav")
            row=dict(generation=0,presentation_timestamp=stamp)
            self.assertIsNone(sky.guard(row,(96,128,3))[0])
            self.assertEqual(sky.guard(row,(96,128,3))[0],"TIME_REVERSED_RESTART_REQUIRED")
            self.assertEqual(sky.guard(dict(row,generation=1),(96,128,3))[0],"GEOMETRY_CHANGED_RESTART_REQUIRED")
