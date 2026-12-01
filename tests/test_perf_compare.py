import unittest
from importlib.util import find_spec
from sagaastro.perf_compare import compare,equivalence

@unittest.skipUnless(find_spec("cv2") and find_spec("numpy"),"video dependencies absent")
class PerfCompareTests(unittest.TestCase):
    def test_exact_records(self):
        self.assertEqual(equivalence(64,64,3),8)
    def test_paired_subprocess(self):
        r=compare(64,64,3,1)
        self.assertEqual(r["equal_detection_records"],8)
        self.assertEqual(r["summary"]["reference"]["history_bytes"],4*r["summary"]["optimized"]["history_bytes"])
        self.assertGreater(r["speedup"],0)
        self.assertEqual(r["full_pipeline_30fps"],"NOT_RUN")
