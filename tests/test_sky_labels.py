import unittest,tempfile,json
from pathlib import Path
from importlib.util import find_spec
from sagaastro.sky_labels import load_labels,display_predictions
from sagaastro.catalog import Catalog,Star

class LabelTests(unittest.TestCase):
    def test_catalog_binding_and_duplicate_segments(self):
        c=Catalog((Star("a",0,0,1),Star("b",1,0,2)),{"sha256":"fixture"})
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"labels.json"
            obj=dict(format_version=1,catalog_sha256="fixture",source="fixture",license="fixture",
                     names={"a":"星 A"},segments=[dict(name="fixture",a="a",b="b")])
            p.write_text(json.dumps(obj));self.assertEqual(load_labels(p,c)["names"]["a"],"星 A")
            obj["segments"].append(dict(name="fixture",a="b",b="a"))
            p.write_text(json.dumps(obj))
            with self.assertRaises(ValueError):load_labels(p,c)
            obj["segments"].pop();obj["catalog_sha256"]="wrong";p.write_text(json.dumps(obj))
            with self.assertRaises(ValueError):load_labels(p,c)

@unittest.skipUnless(find_spec("numpy"),"numpy absent")
class DisplayTests(unittest.TestCase):
    def test_separation_and_ambiguity(self):
        from sagaastro.distortion import DistortedCamera
        from sagaastro.optics import Orientation
        c=DistortedCamera(100,50,50);o=Orientation(120,40,0)
        report=dict(point_sources=[dict(x=50.,y=50.,saturated=False)],solution=None,diagnostic="INSUFFICIENT_ASSOCIATIONS")
        stars=[dict(id="a",azimuth_deg=120.,altitude_deg=40.),dict(id="b",azimuth_deg=120.1,altitude_deg=40.),
               dict(id="below",azimuth_deg=120.,altitude_deg=-1.),dict(id="outside",azimuth_deg=300.,altitude_deg=40.)]
        bodies=[dict(name="mars",azimuth_deg=120.,altitude_deg=40.)]
        labels=dict(names={"a":"Fixture A"},segments=[dict(name="fixture",a="a",b="b")],provenance={})
        r=display_predictions(c,o,report,stars,bodies,labels,100,100)
        self.assertEqual(r["ambiguous_sources"],1)
        self.assertIsNone(r["stars"][0]["association_candidate"])
        self.assertEqual([s["status"] for s in r["stars"]],["PREDICTED","PREDICTED","BELOW_HORIZON","OUT_OF_FOV"])
        self.assertEqual(r["solar_system"][0]["status"],"PREDICTED")
        self.assertEqual(r["solar_system_association"],"NOT_ATTEMPTED")
        self.assertEqual(r["constellation_segments"][0]["status"],"PREDICTED_RASTER_CHORD")
        self.assertEqual(r["identification_status"],"NOT_ESTABLISHED")

    def test_planet_conflict_suppresses_star_candidate(self):
        from sagaastro.distortion import DistortedCamera
        from sagaastro.optics import Orientation
        c=DistortedCamera(100,50,50);o=Orientation(120,40)
        report=dict(point_sources=[dict(x=50.,y=50.,saturated=False)],solution=None)
        stars=[dict(id="a",azimuth_deg=120.,altitude_deg=40.)]
        r=display_predictions(c,o,report,stars,[dict(name="mars",azimuth_deg=120.,altitude_deg=40.)],None,100,100)
        self.assertEqual(r["solar_system_conflicted_star_matches"],1)
        self.assertIsNone(r["stars"][0]["association_candidate"])
        self.assertEqual(r["solar_system_association"],"NOT_ATTEMPTED")

    @unittest.skipUnless(find_spec("cv2"),"OpenCV absent")
    def test_constellation_text_and_prediction_status(self):
        import numpy as np
        from sagaastro.sky_labels import render_named
        display=dict(stars=[],solar_system=[],detected_points=[],
            constellation_segments=[dict(name="Fixture",pixel_endpoints=[[30,90],[120,90]]),
                dict(name="Fixture",pixel_endpoints=[[30,90],[60,120]]),
                dict(name="星座",pixel_endpoints=[[30,130],[100,130]])])
        out,r=render_named(np.zeros((200,300),np.uint8),display)
        self.assertEqual(r["constellation_labels_drawn"],1)
        self.assertEqual(r["labels_drawn"],1)
        self.assertTrue(np.any(out[70:90,80:160]))
