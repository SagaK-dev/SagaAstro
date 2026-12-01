import unittest,tempfile,json
from pathlib import Path
from importlib.util import find_spec
from sagaastro.video_batch import run_batch

class BatchLimits(unittest.TestCase):
    def test_reject_duplicate_and_empty(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            with self.assertRaises(ValueError):run_batch([],p/"empty")
            with self.assertRaises(ValueError):run_batch([p/"a.avi",p/"a.avi"],p/"duplicate")
            self.assertFalse((p/"duplicate").exists())

@unittest.skipUnless(find_spec("numpy") and find_spec("cv2"),"video dependencies absent")
class BatchTests(unittest.TestCase):
    def test_independent_sessions_and_failure(self):
        import cv2,numpy as np
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            for name in ("one.avi","two.avi"):
                w=cv2.VideoWriter(str(p/name),cv2.VideoWriter_fourcc(*"MJPG"),10,(64,64))
                if not w.isOpened():w.release();self.skipTest("MJPG encoder unavailable")
                try:
                    for i in range(12):w.write(np.zeros((64,64,3),np.uint8))
                finally:w.release()
            r=run_batch([p/"one.avi",p/"missing.avi",p/"two.avi"],p/"batch",start_frame=2,end_frame=8,archive_policy="deferred")
            self.assertEqual([x["status"] for x in r["results"]],["RANGE_PROCESSED","FAILED","RANGE_PROCESSED"])
            self.assertEqual(r["failed_or_incomplete"],1)
            self.assertEqual(r["results"][2]["processed_frames"],6)
            self.assertEqual(len((p/"batch/batch-results.jsonl").read_text().splitlines()),3)
            self.assertEqual(json.loads((p/"batch/batch-summary.json").read_text()),r)
            with self.assertRaises(FileExistsError):run_batch([p/"one.avi"],p/"batch")
