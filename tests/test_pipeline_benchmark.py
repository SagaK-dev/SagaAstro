import unittest
from importlib.util import find_spec
from sagaastro.pipeline_benchmark import benchmark_pipeline

@unittest.skipUnless(find_spec("cv2") and find_spec("numpy"),"video dependencies absent")
class PipelineBenchmarkTests(unittest.TestCase):
    def test_replay_counts_and_scope(self):
        r=benchmark_pipeline(width=64,height=64,frames=12)
        self.assertEqual(r["frames"],12)
        self.assertEqual(r["archive"]["written_frames"],12)
        self.assertEqual(r["integrity"],"CONSISTENT")
        self.assertIsNone(r["camera_latency_ms"])
        self.assertEqual(r["real_camera_30fps"],"NOT_RUN")
    def test_invalid_dimensions(self):
        with self.assertRaises(ValueError):benchmark_pipeline(width=33,height=64)
