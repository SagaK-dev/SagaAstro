import json,hashlib,tempfile,unittest
from pathlib import Path
from importlib.util import find_spec
from sagaastro.catalog import load_catalog,search,predict
from sagaastro.stars import extract_sources

class CatalogTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.root=Path(t.name)
        self.csv=self.root/"stars.csv"; self.manifest=self.root/"manifest.json"
        self.csv.write_bytes(b"id,ra_deg,dec_deg,magnitude\nS1,100,20,2\nS2,120,30,\n")
        self.meta=dict(name="synthetic",version="1",source_url="synthetic fixture",license="test fixture",
                       frame="ICRS",epoch="J2000.0",sha256=hashlib.sha256(self.csv.read_bytes()).hexdigest())
        self.manifest.write_text(json.dumps(self.meta))
    def test_load_search(self):
        cat=load_catalog(self.csv,self.manifest)
        self.assertEqual(search(cat,"s1")[0].id,"S1")
        self.assertIsNone(cat.stars[1].magnitude)
        self.assertEqual(cat.metadata["license_status"],"DECLARED_NOT_VERIFIED")
    def test_tamper(self):
        self.csv.write_bytes(b"changed")
        with self.assertRaises(ValueError): load_catalog(self.csv,self.manifest)
    def test_duplicate(self):
        self.csv.write_bytes(b"id,ra_deg,dec_deg,magnitude\nS1,0,0,1\nS1,10,0,2\n")
        self.meta["sha256"]=hashlib.sha256(self.csv.read_bytes()).hexdigest()
        self.manifest.write_text(json.dumps(self.meta))
        with self.assertRaises(ValueError): load_catalog(self.csv,self.manifest)
    @unittest.skipUnless(find_spec("astropy"),"astropy absent")
    def test_prediction(self):
        cat=load_catalog(self.csv,self.manifest)
        r=predict(cat,"2020-01-01T00:00:00Z",35,138,0)
        from sagaastro.astronomy import icrs_to_horizontal
        h=icrs_to_horizontal(100,20,"2020-01-01T00:00:00Z",35,138,0)
        self.assertAlmostEqual(r["stars"][0]["azimuth_deg"],h["azimuth_deg"])
        self.assertEqual(r["stars"][0]["status"],"PREDICTED")

@unittest.skipUnless(find_spec("cv2") and find_spec("numpy"),"video dependencies absent")
class StarTests(unittest.TestCase):
    def test_points_and_streak(self):
        import numpy as np
        y,x=np.indices((100,100))
        image=(10+150*np.exp(-((x-30.4)**2+(y-40.6)**2)/4)).astype(np.uint8)
        image[70,10:40]=200
        r=extract_sources(image)
        self.assertEqual(len(r["sources"]),1)
        self.assertAlmostEqual(r["sources"][0].x,30.4,delta=.3)
        self.assertAlmostEqual(r["sources"][0].y,40.6,delta=.3)
        self.assertIsNone(r["sources"][0].centroid_uncertainty_px)
    def test_saturation(self):
        import numpy as np
        image=np.zeros((50,50),dtype=np.uint8)
        image[20:23,20:23]=255
        self.assertTrue(extract_sources(image)["sources"][0].saturated)
    def test_empty(self):
        import numpy as np
        self.assertEqual(extract_sources(np.zeros((40,40),dtype=np.uint8))["sources"],[])
