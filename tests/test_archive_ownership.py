import unittest,tempfile,json
from pathlib import Path
from importlib.util import find_spec
from sagaastro.deferred_archive import DeferredRecorder
from sagaastro.writer import ArchiveWorker
from sagaastro.events import EventRecorder

@unittest.skipUnless(find_spec("numpy") and find_spec("cv2"),"video dependencies absent")
class OwnershipTests(unittest.TestCase):
    def test_shared_and_external_copy(self):
        import numpy as np
        from sagaastro.png import encode_png
        with tempfile.TemporaryDirectory() as d:
            r=EventRecorder(Path(d)/"events",pre=0,post=0)
            worker=ArchiveWorker(r,encode_png)
            worker.start()
            a=np.zeros((32,32),dtype=np.uint8);a.setflags(write=False)
            b=np.zeros((32,32),dtype=np.uint8)
            worker.submit(0,a,{},True,_owned_readonly=True)
            worker.submit(1,b,{},True);b[:]=255
            with self.assertRaises(ValueError):worker.submit(2,b,{},True,_owned_readonly=True)
            worker.finish("TEST")
            s=worker.stats()
            self.assertEqual(s["archive_copy_bytes"],1024)
            self.assertEqual(s["shared_image_bytes"],1024)
            import cv2
            for p in r.root.glob("*/*.png"):
                self.assertEqual(int(cv2.imread(str(p),0).max()),0)
    def test_post_batch_equality(self):
        import numpy as np
        from sagaastro.png import encode_png
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);reports=[]
            for n in (1,3):
                r=DeferredRecorder(root/str(n),encoder=encode_png,pre=2,post=3,encode_workers=n)
                try:
                    for i in range(3):r.accept_raw(i,np.full((32,32),i,dtype=np.uint8),{},i==2)
                    r.accept_batch([("frame",i,np.full((32,32),i,dtype=np.uint8),{},i==4,False) for i in range(3,6)])
                    r.accept_batch([("frame",i,np.full((32,32),i,dtype=np.uint8),{},False,i==8) for i in range(6,9)])
                    r.finish()
                    reports.append([json.loads(p.read_text()) for p in r.root.glob("*/manifest.json")])
                    if n==3:self.assertEqual(r.stats()["post_parallel_batches"],2)
                finally:r.close()
                self.assertIsNone(r._pool)
            for rows in reports:
                for m in rows:m.pop("event_id")
            self.assertEqual(*reports)

    def test_capture_owns_readonly_copy(self):
        import numpy as np
        from sagaastro.capture import Frame
        from sagaastro.pipeline import CaptureWorker
        class Source:
            def __enter__(self):self.i=0;self.image=np.zeros((4,4),dtype=np.uint8);return self
            def __exit__(self,*args):pass
            def read(self):
                if self.i==2:return None
                self.image[:]=self.i
                self.i+=1
                return Frame(self.i,self.image,"test",self.i,None)
        with CaptureWorker(Source,readonly_frames=True) as worker:
            frames=list(worker)
        self.assertFalse(frames[0].image.flags.writeable)
        self.assertTrue(frames[0].image.flags.owndata)
        self.assertEqual(int(frames[0].image.max()),0)
        self.assertEqual(int(frames[1].image.max()),1)
        self.assertEqual(worker.stats()["owned_copy_bytes"],32)
