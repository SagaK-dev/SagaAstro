import unittest,tempfile
from pathlib import Path
from importlib.util import find_spec

@unittest.skipUnless(all(find_spec(x) for x in ("PIL","cv2","numpy")),"photo dependencies absent")
class StackTests(unittest.TestCase):
    def test_alignment_coverage_and_hash(self):
        import numpy as np,cv2
        from PIL import Image
        from sagaastro.photo_stack import stack_photos,verify_stack
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);a=np.zeros((200,200),np.uint8)
            for x,y in ((20,25),(60,37),(113,24),(166,64),(32,92),(85,83),(133,108),(52,145),(105,162),(172,157),(145,185),(19,172)):
                a[y-1:y+2,x-1:x+2]=180
            b=cv2.warpAffine(a,np.float32([[1,0,5],[0,1,-3]]),(200,200))
            b[120,80]=100
            paths=[root/"a.png",root/"b.png"]
            for path,img in zip(paths,(a,b)):Image.fromarray(img).save(path)
            original=[p.read_bytes() for p in paths]
            r=stack_photos(paths,root/"out",method="translation")
            self.assertEqual(r["coverage_min"],1)
            self.assertEqual(r["coverage_max"],2)
            mean=cv2.imread(str(root/"out/mean.png"),0)
            coverage=cv2.imread(str(root/"out/coverage.png"),cv2.IMREAD_UNCHANGED)
            self.assertEqual(mean[123,75],50)
            self.assertEqual(coverage[123,75],2)
            self.assertEqual(mean[25,20],180)
            self.assertEqual(verify_stack(root/"out",paths)["status"],"CONSISTENT")
            self.assertEqual(original,[p.read_bytes() for p in paths])
            (root/"out/coverage.png").write_bytes(b"bad")
            self.assertEqual(verify_stack(root/"out")["status"],"INCONSISTENT")
    def test_duplicate_rejected(self):
        from PIL import Image
        from sagaastro.photo_stack import stack_photos
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);Image.new("L",(64,64)).save(p/"a.png")
            (p/"b.png").write_bytes((p/"a.png").read_bytes())
            with self.assertRaises(ValueError):stack_photos([p/"a.png",p/"b.png"],p/"out")
            self.assertFalse((p/"out").exists())
