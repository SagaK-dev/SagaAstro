import unittest,tempfile
from pathlib import Path
from importlib.util import find_spec

@unittest.skipUnless(all(find_spec(x) for x in ("PIL","cv2","numpy")),"photo dependencies absent")
class AutoTests(unittest.TestCase):
    def test_auto_and_verifier(self):
        import numpy as np,cv2
        from PIL import Image
        from sagaastro.photo_registration import compare_photos,verify_pair
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);a=np.zeros((200,200),np.uint8)
            for x,y in ((20,25),(60,37),(113,24),(166,64),(32,92),(85,83),(133,108),(52,145),(105,162),(172,157),(145,185),(19,172)):
                a[y-1:y+2,x-1:x+2]=180
            b=cv2.warpAffine(a,np.float32([[1,0,5],[0,1,-3]]),(200,200))
            b[120:123,80:83]=220
            Image.fromarray(a).save(root/"a.png");Image.fromarray(b).save(root/"b.png")
            r=compare_photos(root/"a.png",root/"b.png",None,root/"out")
            self.assertEqual(r["association"]["matched"],12)
            self.assertFalse(r["association"]["holdout_identity_independent"])
            self.assertEqual(len(r["difference"]["candidates"]),1)
            self.assertEqual(verify_pair(root/"out",root/"a.png",root/"b.png")["status"],"CONSISTENT")
            (root/"out/positive.png").write_bytes(b"bad")
            self.assertEqual(verify_pair(root/"out")["status"],"INCONSISTENT")
    def test_insufficient_and_ambiguous(self):
        import numpy as np
        from sagaastro.photo_auto import auto_landmarks
        a=np.zeros((200,200),np.uint8)
        with self.assertRaises(ValueError):auto_landmarks(a,a)
        # Repeated constellation: two equally plausible translations.
        for x,y in ((20,20),(40,25),(65,20),(25,40),(42,49),(70,40),(22,70),(48,74),(65,65)):
            a[y-1:y+2,x-1:x+2]=180
            a[y-1:y+2,x+90-1:x+90+2]=180
        b=a.copy();b[:,100:]=0
        with self.assertRaisesRegex(ValueError,"ambiguous"):auto_landmarks(a,b)
