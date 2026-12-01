import unittest,tempfile,json
from pathlib import Path
from importlib.util import find_spec
from sagaastro.events import EventRecorder,EvidenceFrame
from sagaastro.deferred_archive import DeferredRecorder

@unittest.skipUnless(find_spec("numpy") and find_spec("cv2"),"video dependencies absent")
class DeferredTests(unittest.TestCase):
    def setUp(self):
        import numpy as np
        from sagaastro.png import encode_png
        self.np=np;self.encode=encode_png
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup)
        self.root=Path(d.name)
    def image(self,i):return self.np.full((32,32,3),i,dtype=self.np.uint8)
    def manifest(self,name):
        return sorted([json.loads(p.read_text()) for p in (self.root/name).glob("*/manifest.json")],key=lambda m:m["trigger_frame"])
    def test_quiet_no_encoding(self):
        r=DeferredRecorder(self.root/"quiet",encoder=self.encode,pre=2)
        for i in range(20):r.accept_raw(i,self.image(i),{},False)
        self.assertEqual(r.stats()["encoded_frames"],0)
        self.assertEqual(r.stats()["ring_frames"],2)
    def test_exact_event_bytes_and_manifest(self):
        a=EventRecorder(self.root/"eager",pre=2,post=2)
        b=DeferredRecorder(self.root/"deferred",encoder=self.encode,pre=2,post=2)
        for i in range(18):
            image=self.image(i);trigger=i in (4,5,12)
            a.accept(EvidenceFrame(i,self.encode(image),{"i":i}),trigger)
            b.accept_raw(i,image,{"i":i},trigger)
        a.finish();b.finish()
        ma,mb=self.manifest("eager"),self.manifest("deferred")
        for m in ma+mb:m.pop("event_id")
        self.assertEqual(ma,mb)
        self.assertLess(b.stats()["encoded_frames"],18)
    def test_raw_budget_and_gap(self):
        r=DeferredRecorder(self.root/"r",encoder=self.encode,pre=4,post=1,ring_bytes=3072)
        for i in range(3):r.accept_raw(i,self.image(i),{},False)
        self.assertEqual(r.stats()["ring_frames"],1)
        self.assertEqual(r.stats()["ring_byte_evictions"],2)
        r.accept_raw(5,self.image(5),{},True)
        r.finish()
        self.assertEqual([f["frame"] for f in self.manifest("r")[0]["frames"]],[5])
        self.assertLessEqual(r.stats()["peak_ring_decoded_bytes"],3072)
    def test_trigger_budget(self):
        png=self.encode(self.image(2))
        r=DeferredRecorder(self.root/"r",encoder=self.encode,pre=2,post=0,session_bytes=len(png))
        r.accept_raw(0,self.image(0),{},False)
        r.accept_raw(1,self.image(1),{},False)
        r.accept_raw(2,self.image(2),{},True)
        m=self.manifest("r")[0]
        self.assertTrue(m["trigger_saved"])
        self.assertEqual(m["pre_frames_saved"],0)
    def test_worker_roundtrip(self):
        from sagaastro.pipeline_benchmark import benchmark_pipeline
        r=benchmark_pipeline(width=64,height=64,frames=20,archive_policy="deferred",pattern="quiet")
        self.assertEqual(r["archive"]["encoded_frames"],0)
        self.assertEqual(r["archive"]["written_frames"],20)
        self.assertEqual(r["integrity"],"CONSISTENT")
