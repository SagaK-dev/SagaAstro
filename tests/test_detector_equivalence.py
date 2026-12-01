import unittest
from importlib.util import find_spec
from sagaastro.detection import TransientDetector

@unittest.skipUnless(find_spec("cv2") and find_spec("numpy"),"video dependencies absent")
class EquivalenceTests(unittest.TestCase):
    def test_exact_histogram_statistics(self):
        import numpy as np,cv2
        from sagaastro.robust_stats import median_mad
        rng=np.random.default_rng(7)
        for shape in ((3,3),(2,2),(80,81),(80,80)):
            for _ in range(12):
                a=rng.integers(-510,511,size=shape).astype(np.float32)/2
                m=float(np.median(a));mad=float(np.median(np.abs(a-m)))
                self.assertEqual(median_mad(a,cv2,np),(m,mad))
        a=np.array([[-255.,255.]],np.float32)
        self.assertEqual(median_mad(a,cv2,np),(0.,255.))
    def test_all_history_lengths(self):
        import numpy as np,cv2
        from sagaastro.robust_stats import background
        rng=np.random.default_rng(5)
        for n in range(3,32):
            images=rng.integers(0,256,size=(n,19,23),dtype=np.uint8)
            np.testing.assert_array_equal(background(list(images),cv2,np),np.median(images,axis=0))
    def test_pipeline_equality(self):
        import numpy as np
        rng=np.random.default_rng(42)
        for n in (3,4,5,6,9,31):
            ref=TransientDetector(history=n,engine="reference")
            opt=TransientDetector(history=n)
            for i in range(n+15):
                image=rng.integers(0,30,size=(49,64),dtype=np.uint8)
                if i%3==0:image[15,10:30]=230
                if i==n+4:image[:]=200
                self.assertEqual(ref.process(image),opt.process(image))
            self.assertEqual(ref.process(np.zeros((8,9,3),dtype=np.uint8)),opt.process(np.zeros((8,9,3),dtype=np.uint8)))
    def test_owns_history_and_memory(self):
        import numpy as np
        image=np.zeros((64,64),dtype=np.uint8)
        d=TransientDetector()
        d.process(image);image[:]=255
        self.assertEqual(int(d.history[0].max()),0)
        self.assertEqual(d.history[0].nbytes,64*64)
    def test_all_permutations_median5(self):
        import numpy as np,cv2,itertools
        from sagaastro.robust_stats import background
        a=np.array(list(itertools.permutations(range(5))),dtype=np.uint8).T.reshape(5,10,12)
        np.testing.assert_array_equal(background(list(a),cv2,np),np.full((10,12),2))
