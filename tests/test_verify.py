import tempfile,unittest,json
from pathlib import Path
from sagaastro.events import EventRecorder,EvidenceFrame,write_json
from sagaastro.verify import verify_session

class VerifyTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        write_json(self.root/"session.json",{"format_version":1})
        r=EventRecorder(self.root/"events",pre=0,post=0)
        r.accept(EvidenceFrame(0,b"fixture",{}),True)
        write_json(self.root/"summary.json",{"processed_frames":1,"archive":r.stats()})
        (self.root/"analysis.jsonl").write_text('{"type":"frame","index":0}\n{"type":"final_tracks","tracks":[]}\n')
    def test_consistent(self):
        self.assertEqual(verify_session(self.root)["status"],"CONSISTENT")
    def test_missing_summary(self):
        (self.root/"summary.json").unlink()
        self.assertEqual(verify_session(self.root)["status"],"INCONSISTENT")
    def test_extra_file(self):
        next((self.root/"events").iterdir()).joinpath("extra").touch()
        self.assertEqual(verify_session(self.root)["status"],"INCONSISTENT")
    def test_unsafe_path(self):
        p=next((self.root/"events").glob("*/manifest.json"))
        m=json.loads(p.read_text())
        m["frames"][0]["file"]="../escape.png"
        p.write_text(json.dumps(m))
        self.assertEqual(verify_session(self.root)["status"],"INCONSISTENT")
    def test_incomplete_log(self):
        (self.root/"analysis.jsonl").write_text('{"type":"frame","index":0}\n')
        self.assertEqual(verify_session(self.root)["status"],"INCONSISTENT")
