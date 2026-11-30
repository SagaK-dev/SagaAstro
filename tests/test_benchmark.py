import unittest
from importlib.util import find_spec
from sagaastro.benchmark import benchmark

@unittest.skipUnless(find_spec("cv2") and find_spec("numpy"),"video dependencies absent")
class BenchmarkTests(unittest.TestCase):
    def test_scope(self):
        r=benchmark(width=64,height=64,frames=3)
        self.assertGreater(r["detector_fps"],0)
        self.assertIsNone(r["end_to_end_latency_ms"])
        self.assertEqual(r["frames"],3)
    def test_limits(self):
        with self.assertRaises(ValueError):benchmark(width=20000)
