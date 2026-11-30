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
