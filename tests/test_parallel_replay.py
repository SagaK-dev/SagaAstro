import unittest
from importlib.util import find_spec
from sagaastro.archive_compare import compare_archive

@unittest.skipUnless(find_spec("numpy") and find_spec("cv2"),"video dependencies absent")
class ParallelReplayTests(unittest.TestCase):
    def test_parallel_exact_replay(self):
        r=compare_archive(width=64,height=64,frames=30,repeats=1,encode_workers=3)
        self.assertEqual(r["equal_analysis_records"],31)
        self.assertGreater(r["equal_png_hashes"],0)
        self.assertGreater(r["runs"]["deferred"][0]["archive"]["parallel_batches"],0)
