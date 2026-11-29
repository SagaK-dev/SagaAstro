import hashlib,json,tempfile,unittest
from pathlib import Path
from sagaastro.events import EventRecorder,EvidenceFrame

def frame(i): return EvidenceFrame(i,b"test"+bytes([i]),{"test":True})

class EventTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)/"events"
    def manifests(self):
        return [json.loads(p.read_text()) for p in self.root.glob("*/manifest.json")]
    def test_pre_post(self):
        r=EventRecorder(self.root,pre=2,post=2)
        for i in range(6): r.accept(frame(i),i==3)
        m=self.manifests()[0]
        self.assertEqual([f["frame"] for f in m["frames"]],[1,2,3,4,5])
        self.assertEqual(m["termination"],"POST_WINDOW_FINISHED")
        for f in m["frames"]:
            content=(self.root/m["event_id"]/f["file"]).read_bytes()
            self.assertEqual(hashlib.sha256(content).hexdigest(),f["sha256"])
    def test_truncation(self):
        r=EventRecorder(self.root,pre=0,post=2,max_event_frames=3)
        for i in range(4): r.accept(frame(i),True)
        self.assertEqual(self.manifests()[0]["termination"],"LIMIT_TRUNCATED")
    def test_ring_bound(self):
        r=EventRecorder(self.root,pre=5,ring_bytes=6)
        for i in range(4): r.accept(frame(i),False)
        self.assertEqual(r.stats()["ring_frames"],1)
    def test_gap(self):
        r=EventRecorder(self.root,pre=2,post=2)
        r.accept(frame(0),True)
        r.accept(frame(3),False)
        self.assertEqual(self.manifests()[0]["termination"],"FRAME_DISCONTINUITY")
    def test_no_overwrite(self):
        EventRecorder(self.root)
        with self.assertRaises(FileExistsError): EventRecorder(self.root)
    def test_budget(self):
        r=EventRecorder(self.root,pre=0,post=2,session_bytes=5)
        r.accept(frame(0),True)
        r.accept(frame(1),True)
        r.accept(frame(2),True)
        self.assertEqual(r.stats()["png_bytes"],5)
        self.assertEqual(r.stats()["suppressed_triggers"],1)
        self.assertEqual(self.manifests()[0]["termination"],"LIMIT_TRUNCATED")

    def test_reserve_trigger_before_pre_roll(self):
        r=EventRecorder(self.root,pre=2,post=0,session_bytes=5)
        r.accept(frame(0),False)
        r.accept(frame(1),True)
        m=self.manifests()[0]
        self.assertTrue(m["trigger_saved"])
        self.assertEqual(m["pre_frames_saved"],0)
        self.assertEqual([row["frame"] for row in m["frames"]],[1])
