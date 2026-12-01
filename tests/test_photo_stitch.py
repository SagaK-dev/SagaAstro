import unittest
from importlib.util import find_spec

@unittest.skipUnless(find_spec("numpy") and find_spec("cv2"),"video dependencies absent")
class StitchTests(unittest.TestCase):
    def test_long_line_no_duplicates(self):
        import numpy as np
        from sagaastro.photo_stitch import stitch_lines
        a=np.zeros((512,768),np.uint8);a[100,50:700]=200
        s,r=stitch_lines(a,tile_size=256,halo=32)
        self.assertEqual(len(s),1)
        self.assertEqual(s[0]["axis_endpoints_xy"],[[50.,100.],[699.,100.]])
        self.assertEqual(s[0]["core_tiles_crossed"],3)
        self.assertEqual(s[0]["area_px"],650)
        self.assertEqual(r["foreground_pixels"],650)
    def test_diagonal_and_gap(self):
        import numpy as np
        from sagaastro.photo_stitch import stitch_lines
        a=np.zeros((512,512),np.uint8)
        for i in range(50,450):
            if i not in range(250,260):a[i,i]=200
        s,r=stitch_lines(a,tile_size=256)
        self.assertEqual(len(s),2)
        self.assertEqual(sum(q["area_px"] for q in s),390)
    def test_limit_and_edge(self):
        import numpy as np
        from sagaastro.photo_stitch import stitch_lines
        a=np.zeros((256,512),np.uint8);a[40,:]=200
        s,r=stitch_lines(a,tile_size=256,foreground_limit=100)
        self.assertEqual(s,[])
        self.assertEqual(r["status"],"FOREGROUND_LIMIT_UNRESOLVED")
        s,r=stitch_lines(a,tile_size=256)
        self.assertEqual(s,[])
        self.assertEqual(r["edge_rejected"],1)

    @unittest.skipUnless(find_spec("PIL"),"photo dependencies absent")
    def test_48mp_native_stitch_file(self):
        import numpy as np,tempfile
        from pathlib import Path
        from PIL import Image
        from sagaastro.photo import analyze_photo,verify_photo
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/"native.png"
            a=np.zeros((6000,8000),np.uint8)
            a[3000,500:7500]=200
            a[2050:2053,3000:3003]=190
            Image.fromarray(a).save(p);del a
            r=analyze_photo(p,root/"out",tile_size=2048,stitch=True)
            self.assertEqual((r["source"]["width"],r["source"]["height"]),(8000,6000))
            self.assertEqual(r["analysis_geometry"]["method"],"IDENTITY")
            self.assertEqual(r["point_sources"][0]["source_xy"],[3001.,2051.])
            self.assertEqual(len(r["linear_features"]["candidates"]),1)
            q=r["linear_features"]["candidates"][0]
            self.assertEqual(q["source_axis_endpoints_xy"],[[500.,3000.],[7499.,3000.]])
            self.assertEqual(q["area_px"],7000)
            self.assertEqual(q["core_tiles_crossed"],4)
            self.assertEqual(verify_photo(root/"out",p)["status"],"CONSISTENT")
    @unittest.skipUnless(find_spec("PIL"),"photo dependencies absent")
    def test_batch_stitch(self):
        import numpy as np,tempfile
        from pathlib import Path
        from PIL import Image
        from sagaastro.photo_batch import run_batch
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/"sky.png";a=np.zeros((512,768),np.uint8)
            a[100,50:700]=200;Image.fromarray(a).save(p)
            r=run_batch([p],root/"batch",tile_size=256,stitch=True)
            self.assertEqual(r["successful"],1)
            self.assertEqual(r["results"][0]["linear_features"],1)
            self.assertEqual(r["results"][0]["line_status"],"STITCHED_LINEAR_FEATURE_CANDIDATES")
            with self.assertRaises(ValueError):run_batch([p],root/"bad",stitch=True)
            self.assertFalse((root/"bad").exists())
