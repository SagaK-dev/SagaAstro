import unittest
from importlib.util import find_spec
@unittest.skipUnless(find_spec("numpy"),"numpy absent")
class RobustStackTests(unittest.TestCase):
    def test_gain_offset(self):
        import numpy as np
        from sagaastro.stack_robust import normalize_aligned
        a=np.full((100,100),20,np.uint8)
        rows=[]
        for x,y in ((15,15),(45,15),(75,15),(15,45),(45,45),(75,45),(45,75)):
            a[y-1:y+2,x-1:x+2]=120;rows.append(dict(reference_xy=[x,y]))
        b=(a//2+5).astype(np.uint8)
        corrected,r=normalize_aligned(a,b,np.ones(a.shape,bool),rows[:4],rows[4:])
        self.assertAlmostEqual(r["gain"],2)
        self.assertAlmostEqual(r["offset_adu"],-10)
        np.testing.assert_array_equal(corrected,a)
    def test_reject_one_outlier_and_keep_low_coverage(self):
        import numpy as np
        from sagaastro.stack_robust import robust_mean
        frames=[np.full((2,2),20,np.float32) for _ in range(5)]
        frames[-1][0,0]=220;frames[-1][0,1]=220
        masks=[np.ones((2,2),bool) for _ in frames];masks[0][0,1]=False
        mean,c,r=robust_mean(frames,masks)
        self.assertEqual(mean[0,0],20)
        self.assertEqual(c[0,0],4)
        self.assertEqual(r[0,0],1)
        self.assertEqual(mean[0,1],70)
        self.assertEqual(c[0,1],4)
        self.assertEqual(r[0,1],0)
    @unittest.skipUnless(find_spec("PIL") and find_spec("cv2"),"photo dependencies absent")
    def test_stack_end_to_end(self):
        import numpy as np,cv2,tempfile
        from pathlib import Path
        from PIL import Image
        from sagaastro.photo_stack import stack_photos,verify_stack
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);a=np.full((200,200),20,np.uint8)
            for x,y in ((20,25),(60,37),(113,24),(166,64),(32,92),(85,83),(133,108),(52,145),(105,162),(172,157),(145,185),(19,172)):
                a[y-1:y+2,x-1:x+2]=180
            paths=[]
            for i in range(5):
                b=a.copy()
                if i:b=(b//2+5).astype(np.uint8);b[110+i,25]=16
                if i==4:b[120,80]=110
                p=root/f"{i}.png";Image.fromarray(b).save(p);paths.append(p)
            r=stack_photos(paths,root/"out",method="translation",normalize=True,clip_sigma=3)
            self.assertGreaterEqual(r["rejected_samples"],1)
            mean=cv2.imread(str(root/"out/mean.png"),0);rejected=cv2.imread(str(root/"out/rejected.png"),cv2.IMREAD_UNCHANGED)
            self.assertEqual(mean[120,80],20)
            self.assertEqual(rejected[120,80],1)
            self.assertEqual(verify_stack(root/"out",paths)["status"],"CONSISTENT")
            (root/"out/rejected.png").write_bytes(b"bad")
            self.assertEqual(verify_stack(root/"out")["status"],"INCONSISTENT")
