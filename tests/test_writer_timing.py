import unittest
from datetime import datetime,timezone,timedelta
from sagaastro.writer import ArchiveWorker
from sagaastro.timing import TimingMonitor
from sagaastro.capture import Frame
from sagaastro.pipeline import CaptureWorker

class Image:
    nbytes=4
    def copy(self): return Image()

class Recorder:
    def __init__(self): self.frames=[]; self.reason=None
    def accept(self,frame,trigger,discontinuity=False): self.frames.append(frame.index)
    def finish(self,reason): self.reason=reason
    def stats(self): return {}

class WriterTests(unittest.TestCase):
    def test_drain(self):
        r=Recorder()
        w=ArchiveWorker(r,lambda image:b"png",capacity=1)
        w.start()
        for i in range(10): w.submit(i,Image(),{},False)
        w.finish("DONE")
        self.assertEqual(r.frames,list(range(10)))
        self.assertEqual(w.stats()["written_frames"],10)
        self.assertEqual(r.reason,"DONE")
    def test_failure_no_success(self):
        def fail(image): raise OSError("disk/encoder failure")
        w=ArchiveWorker(Recorder(),fail)
        w.start()
        w.submit(0,Image(),{},True)
        self.assertTrue(w.done.wait(2))
        with self.assertRaises(RuntimeError): w.finish("DONE")
        with self.assertRaises(RuntimeError): w.stats()

class TimingTests(unittest.TestCase):
    def test_wall_jump_and_unknown_exposure(self):
        t=TimingMonitor()
        utc=datetime(2026,1,1,tzinfo=timezone.utc)
        t.sample(Frame(0,None,utc.isoformat(),0,0))
        s=t.sample(Frame(1,None,(utc+timedelta(seconds=10)).isoformat(),1000000000,0))
        self.assertEqual(s["host_clock_status"],"HOST_CLOCK_STEP_SUSPECTED")
        self.assertEqual(s["media_clock_status"],"REPEATED_OR_REVERSED")
        self.assertIsNone(s["exposure_utc"])
    def test_reconnect_resets_clock_comparison(self):
        t=TimingMonitor()
        t.sample(Frame(0,None,"2026-01-01T00:00:00+00:00",1,0))
        s=t.sample(Frame(1,None,"2026-01-01T00:01:00+00:00",2,0,generation=1))
        self.assertEqual(s["host_clock_status"],"HOST_CLOCK_UNVERIFIED")

class ReconnectTests(unittest.TestCase):
    def test_reconnect_keeps_global_index(self):
        class Source:
            def __init__(self,fail): self.fail=fail; self.i=0
            def __enter__(self): return self
            def __exit__(self,*args): pass
            def read(self):
                if self.i:
                    if self.fail: raise OSError("disconnected")
                    return None
                self.i+=1
                return Frame(0,Image(),"test",0,None)
        sources=iter([Source(True),Source(False)])
        with CaptureWorker(lambda:next(sources),live=True,reconnect_attempts=1,reconnect_delay=0) as w:
            rows=list(w)
        self.assertEqual([(f.index,f.generation) for f in rows],[(0,0),(1,1)])
        self.assertEqual(w.stats()["reconnect_attempts_used"],1)
    def test_recorded_reconnect_rejected(self):
        with self.assertRaises(ValueError): CaptureWorker(lambda:None,reconnect_attempts=1)
