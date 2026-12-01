import unittest
from importlib.util import find_spec
@unittest.skipUnless(find_spec("numpy"),"numpy absent")
class SimilarityTests(unittest.TestCase):
    def fixture(self):
        import numpy as np
        a=np.array([(20,25),(60,37),(113,24),(166,64),(32,92),(85,83),(133,108),(52,145),(105,162),(172,157),(145,185),(19,172)],float)
        b=(a[:,0]+1j*a[:,1]-complex(30,10))/(1.2*np.exp(.22j))
        return a,np.column_stack((b.real,b.imag))
    def test_rotated_scaled_reordered(self):
        import numpy as np
        from sagaastro.photo_similarity import match_similarity
        a,b=self.fixture();order=np.array([5,3,7,1,4,0,8,2,10,9,6,11])
        # Center both arrays inside a plausible image domain.
        b=b+50
        pairs,meta=match_similarity(a,np.vstack((b[order],[[300,300]])))
        self.assertEqual(len(pairs),12)
        self.assertTrue(all(i==order[j] for i,j in pairs))
        self.assertGreater(meta["evaluated_hypotheses"],0)
    def test_search_budget(self):
        from sagaastro.photo_similarity import match_similarity
        a,b=self.fixture()
        with self.assertRaisesRegex(ValueError,"budget"):match_similarity(a,b,max_hypotheses=1)
    def test_repeated_field_refused(self):
        import numpy as np
        from sagaastro.photo_similarity import match_similarity
        a,b=self.fixture();a=a[:9]
        with self.assertRaisesRegex(ValueError,"ambiguous"):
            match_similarity(np.vstack((a,a+[300,0])),a,seed_sources=20)

    @unittest.skipUnless(find_spec("cv2") and find_spec("PIL"),"photo dependencies absent")
    def test_rotated_pixels_end_to_end(self):
        import numpy as np,cv2,tempfile
        from PIL import Image
        from pathlib import Path
        from sagaastro.photo_registration import compare_photos,verify_pair
        a,b=self.fixture()
        y,x=np.indices((256,256))
        image=np.zeros((256,256),np.float32)
        for px,py in a:image+=180*np.exp(-((x-px-25)**2+(y-py-25)**2)/5)
        image=image.astype(np.uint8)
        moving=cv2.warpAffine(image,cv2.getRotationMatrix2D((128,128),12,.95),(256,256))
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);Image.fromarray(image).save(root/"a.png");Image.fromarray(moving).save(root/"b.png")
            r=compare_photos(root/"a.png",root/"b.png",None,root/"out",auto_method="similarity")
            self.assertGreaterEqual(r["association"]["matched"],9)
            self.assertEqual(r["registration"]["diagnostic"],"WITHHELD_RESIDUAL_GATE_PASS")
            self.assertAlmostEqual(r["registration"]["scale"],1/.95,delta=.02)
            self.assertEqual(verify_pair(root/"out",root/"a.png",root/"b.png")["status"],"CONSISTENT")
