import unittest
from importlib.util import find_spec
from sagaastro.archive_compare import compare_archive

@unittest.skipUnless(find_spec("numpy") and find_spec("cv2"),"video dependencies absent")
class CompareTests(unittest.TestCase):
    def test_same_source_sparse(self):
        r=compare_archive(width=64,height=64,frames=30,repeats=1)
        self.assertEqual(r["equal_analysis_records"],31)
        self.assertGreater(r["equal_png_hashes"],0)
        self.assertLess(r["summary"]["deferred"]["encoded_frames_median"],30)
        self.assertEqual(r["summary"]["deferred"]["png_bytes"],r["summary"]["eager"]["png_bytes"])
    def test_quiet(self):
        r=compare_archive(width=64,height=64,frames=16,repeats=1,pattern="quiet")
        self.assertEqual(r["equal_event_manifests"],0)
        self.assertEqual(r["summary"]["deferred"]["encoded_frames_median"],0)
