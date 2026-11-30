import unittest,tempfile,json
from pathlib import Path
from importlib.util import find_spec
from sagaastro.photo_registration import fit_similarity,compare_photos

@unittest.skipUnless(all(find_spec(x) for x in ("PIL","cv2","numpy")),"photo dependencies absent")
class RegistrationTests(unittest.TestCase):
    def setUp(self):
        def row(x,y):return dict(reference_xy=[x,y],moving_xy=[x-4,y-3])
        self.train=[row(x,y) for x,y in ((20,20),(100,20),(20,100),(100,100))]
        self.hold=[row(x,y) for x,y in ((50,30),(30,70),(90,80))]
    def test_translation_and_holdout(self):
        r=fit_similarity(self.train,self.hold,(128,128),(128,128))
        self.assertEqual(r["diagnostic"],"WITHHELD_RESIDUAL_GATE_PASS")
        self.assertAlmostEqual(r["matrix_moving_to_reference"][0][2],4)
        self.assertAlmostEqual(r["matrix_moving_to_reference"][1][2],3)
        self.hold[0]["reference_xy"][0]+=20
        r=fit_similarity(self.train,self.hold,(128,128),(128,128))
        self.assertEqual(r["diagnostic"],"WITHHELD_RESIDUAL_GATE_FAIL")
        with self.assertRaises(ValueError):fit_similarity(self.train,self.hold+[self.train[0]],(128,128),(128,128))
    def test_photo_pair_actual_files(self):
        import numpy as np,cv2
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);a=np.zeros((128,128),np.uint8)
            for row in self.train+self.hold:
                x,y=row["reference_xy"];a[y-1:y+2,x-1:x+2]=180
            b=cv2.warpAffine(a,np.float32([[1,0,-4],[0,1,-3]]),(128,128))
            b[49:52,79:82]=230
            Image.fromarray(a).save(p/"a.png");Image.fromarray(b).save(p/"b.png")
            landmarks=p/"pairs.json";landmarks.write_text(json.dumps(dict(training=self.train,holdout=self.hold)))
            original=(p/"b.png").read_bytes()
            r=compare_photos(p/"a.png",p/"b.png",landmarks,p/"out")
            self.assertEqual(r["difference"]["status"],"SIGNED_DIFFERENCE_CANDIDATES")
            self.assertEqual(len(r["difference"]["candidates"]),1)
            q=r["difference"]["candidates"][0]
            self.assertEqual(q["sign"],"BRIGHTER_IN_MOVING")
            self.assertEqual(q["reference_xy"],[84.,53.])
            self.assertEqual(r["motion"],"NOT_ESTABLISHED")
            self.assertEqual((p/"b.png").read_bytes(),original)
            self.assertEqual(set(r["outputs"]),{"aligned.png","positive.png","negative.png","overlap.png"})
