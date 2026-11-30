import unittest,tempfile,json
from pathlib import Path
from importlib.util import find_spec
from threading import Barrier
from sagaastro.deferred_archive import DeferredRecorder

@unittest.skipUnless(find_spec("numpy") and find_spec("cv2"),"video dependencies absent")
class ParallelTests(unittest.TestCase):
    def test_parallel_manifest_equal(self):
        import numpy as np
        from sagaastro.png import encode_png
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            reports=[]
            for workers in (1,3):
                r=DeferredRecorder(root/str(workers),encoder=encode_png,pre=4,post=2,encode_workers=workers)
                for i in range(14):
                    r.accept_raw(i,np.full((32,32,3),i,dtype=np.uint8),{"index":i},i in (5,10))
                r.finish()
                r.close()
                ms=[json.loads(p.read_text()) for p in (root/str(workers)).glob("*/manifest.json")]
                for m in ms:m.pop("event_id")
                reports.append(sorted(ms,key=lambda m:m["trigger_frame"]))
                if workers==3:
                    self.assertGreater(r.stats()["parallel_batches"],0)
                    self.assertLessEqual(r.stats()["max_parallel_batch_size"],3)
            self.assertEqual(*reports)
    def test_concurrency_and_order(self):
        import numpy as np
        barrier=Barrier(2,timeout=3)
        def encode(im):
            barrier.wait()
            return bytes([int(im[0,0])+1])
        with tempfile.TemporaryDirectory() as temp:
            r=DeferredRecorder(Path(temp)/"events",encoder=encode,pre=1,post=0,encode_workers=2)
            r.accept_raw(0,np.zeros((2,2),dtype=np.uint8),{},False)
            r.accept_raw(1,np.ones((2,2),dtype=np.uint8),{},True)
            m=json.loads(next(r.root.glob("*/manifest.json")).read_text())
            self.assertEqual([f["frame"] for f in m["frames"]],[0,1])
            r.close()
    def test_tight_budget_trigger_first(self):
        import numpy as np
        with tempfile.TemporaryDirectory() as temp:
            r=DeferredRecorder(Path(temp)/"events",encoder=lambda im:b"abc",pre=3,post=0,encode_workers=3,session_bytes=3)
            for i in range(4):r.accept_raw(i,np.zeros((2,2),dtype=np.uint8),{},i==3)
            m=json.loads(next(r.root.glob("*/manifest.json")).read_text())
            self.assertEqual([f["frame"] for f in m["frames"]],[3])
            self.assertTrue(m["trigger_saved"])
            self.assertLessEqual(r.stats()["encoded_frames"],3)
            r.close()
