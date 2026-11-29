import unittest
from sagaastro.capture import Frame
from sagaastro.pipeline import CaptureWorker

class Image:
    nbytes=4
    def copy(self): return Image()

class Fake:
    def __init__(self,n=10,fail=False):
        self.n,self.fail=n,fail
        self.i=0
        self.closed=False
    def __enter__(self): return self
    def __exit__(self,*args): self.closed=True
    def read(self):
        if self.i>=self.n:
            if self.fail: raise OSError("test failure")
            return None
        i=self.i
        self.i+=1
        return Frame(i,Image(),"test",i,None)

class WorkerTests(unittest.TestCase):
    def test_recorded_no_drops(self):
        source=Fake()
        with CaptureWorker(lambda:source,capacity=1) as w:
            self.assertEqual([f.index for f in w],list(range(10)))
        self.assertTrue(source.closed)
        self.assertEqual(w.stats()["queue_drops"],0)
    def test_live_overflow(self):
        with CaptureWorker(lambda:Fake(20),capacity=1,live=True) as w:
            self.assertTrue(w.done.wait(3))
            self.assertEqual([f.index for f in w],[0])
        self.assertEqual(w.stats()["queue_drops"],19)
        self.assertIsNone(w.stats()["device_dropped_frames"])
    def test_error(self):
        source=Fake(1,True)
        with self.assertRaises(RuntimeError):
            with CaptureWorker(lambda:source) as w: list(w)
        self.assertTrue(source.closed)
    def test_early_stop(self):
        source=Fake(10000)
        with CaptureWorker(lambda:source,capacity=1) as w:
            for f in w: break
        self.assertTrue(source.closed)
        self.assertTrue(w.stats()["worker_stopped"])
    def test_frame_limit(self):
        with self.assertRaises(RuntimeError):
            with CaptureWorker(lambda:Fake(1),max_frame_bytes=1) as w: list(w)
