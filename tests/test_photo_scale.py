import unittest,tempfile
from pathlib import Path
from importlib.util import find_spec
from sagaastro.photo_scale import source_xy,validate_limit

class CoordinateTests(unittest.TestCase):
    def test_pixel_centers(self):
        self.assertEqual(source_xy(0,0,dict(scale_x=2,scale_y=3)),[.5,1.])
        self.assertEqual(source_xy(9,19,dict(scale_x=2,scale_y=3)),[18.5,58.])
        with self.assertRaises(ValueError):validate_limit(True)

@unittest.skipUnless(all(find_spec(x) for x in ("PIL","cv2","numpy")),"photo dependencies absent")
class ScaleTests(unittest.TestCase):
    def test_large_photo_actual_decode(self):
        from PIL import Image
        from sagaastro.photo_input import load_photo
        from sagaastro.photo import analyze_photo,verify_photo
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/"large.jpg"
            Image.new("L",(5000,4000),10).save(p)
            before=p.read_bytes()
            with self.assertRaises(ValueError):load_photo(p)
            image,meta=load_photo(p,analysis_max_pixels=1_000_000)
            self.assertLessEqual(image.size,1_000_000)
            self.assertEqual(meta["width"],5000)
            r=analyze_photo(p,root/"out",analysis_max_pixels=1_000_000)
            self.assertEqual(r["analysis_geometry"]["method"],"INTER_AREA")
            self.assertEqual(verify_photo(root/"out",p)["status"],"CONSISTENT")
            self.assertEqual(before,p.read_bytes())
    def test_detection_mapping_and_catalog_guard(self):
        from PIL import Image
        import numpy as np
        from sagaastro.photo import analyze_photo
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/"sky.png"
            a=np.zeros((256,256),np.uint8);a[80:86,100:106]=240
            Image.fromarray(a).save(p)
            r=analyze_photo(p,root/"out",analysis_max_pixels=16384)
            self.assertEqual(len(r["point_sources"]),1)
            self.assertAlmostEqual(r["point_sources"][0]["source_xy"][0],102.5)
            self.assertAlmostEqual(r["point_sources"][0]["source_xy"][1],82.5)
            with self.assertRaises(ValueError):analyze_photo(p,root/"bad",analysis_max_pixels=16384,
                utc="2020-01-01T00:00:00Z",snapshot={},catalog_path=p,manifest_path=p,model_path=p)
