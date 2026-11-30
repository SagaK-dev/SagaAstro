import unittest,tempfile
from pathlib import Path
from importlib.util import find_spec
@unittest.skipUnless(all(find_spec(x) for x in ("PIL","cv2","numpy")),"photo dependencies absent")
class TileTests(unittest.TestCase):
    def test_core_ownership_and_seam(self):
        import numpy as np
        from sagaastro.photo_tiles import extract_tiled
        a=np.zeros((512,512),np.uint8)
        a[99:102,255:258]=190
        a[300,230:290]=220
        p,s,r=extract_tiled(a,tile_size=256,halo=64)
        self.assertEqual(len(p),1)
        self.assertAlmostEqual(p[0]["x"],256)
        self.assertEqual(len(s),1)
        self.assertEqual(s[0]["axis_endpoints_xy"],[[230.,300.],[289.,300.]])
        self.assertEqual(len(r["tiles"]),4)
    def test_large_native_and_preview(self):
        import numpy as np
        from PIL import Image
        from sagaastro.photo import analyze_photo,verify_photo
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/"large.png"
            a=np.zeros((4000,4200),np.uint8);a[2050:2053,3000:3003]=190
            Image.fromarray(a).save(p)
            r=analyze_photo(p,root/"out",tile_size=2048)
            self.assertEqual(r["point_sources"][0]["source_xy"],[3001.,2051.])
            self.assertEqual(r["analysis_geometry"]["method"],"IDENTITY")
            self.assertEqual(r["overlay_geometry"]["method"],"INTER_AREA")
            self.assertEqual(verify_photo(root/"out",p)["status"],"CONSISTENT")
    def test_long_boundary_not_complete(self):
        import numpy as np
        from sagaastro.photo_tiles import extract_tiled
        a=np.zeros((512,768),np.uint8);a[100,50:700]=200
        _,s,r=extract_tiled(a,tile_size=256,halo=32)
        self.assertEqual(s,[])
        self.assertGreater(r["boundary_line_rejections"],0)
        self.assertEqual(r["completeness"],"NOT_ESTABLISHED")
