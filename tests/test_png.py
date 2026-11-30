import unittest
from importlib.util import find_spec
from sagaastro.png import validate_compression,encode_png

class PolicyTests(unittest.TestCase):
    def test_invalid(self):
        for v in (-1,10,True,1.5,"1"):
            with self.assertRaises(ValueError):validate_compression(v)
    def test_valid(self):
        for v in (None,*range(10)):validate_compression(v)

@unittest.skipUnless(find_spec("cv2") and find_spec("numpy"),"video dependencies absent")
class PNGTests(unittest.TestCase):
    def test_lossless_all_levels(self):
        import numpy as np,cv2
        rng=np.random.default_rng(8)
        for shape in ((64,64),(64,64,3)):
            image=rng.integers(0,256,size=shape,dtype=np.uint8)
            for level in (None,0,1,3,9):
                data=encode_png(image,level)
                decoded=cv2.imdecode(np.frombuffer(data,dtype=np.uint8),cv2.IMREAD_UNCHANGED)
                np.testing.assert_array_equal(decoded,image)
    def test_replay_compression_and_timings(self):
        from sagaastro.pipeline_benchmark import benchmark_pipeline
        r=benchmark_pipeline(width=64,height=64,frames=12,png_compression=0)
        self.assertEqual(r["png_compression"],0)
        self.assertEqual(r["integrity"],"CONSISTENT")
        self.assertGreater(r["archive"]["encode_seconds"],0)
        self.assertGreater(r["capture"]["read_seconds"],0)
        self.assertGreater(r["stage_wall_seconds"]["detector"],0)
