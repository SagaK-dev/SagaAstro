import tempfile,unittest,json
from pathlib import Path
from sagaastro.events import EventRecorder,EvidenceFrame,write_json
from sagaastro.verify import verify_session,strict_json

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

    def test_duplicate_json(self):
        (self.root/"session.json").write_text('{"format_version":1,"format_version":1}')
        self.assertEqual(verify_session(self.root)["status"],"INCONSISTENT")
    def test_evidence_missing_from_analysis(self):
        (self.root/"analysis.jsonl").write_text('{"type":"frame","index":1}\n{"type":"final_tracks","tracks":[]}\n')
        r=verify_session(self.root)
        self.assertIn("evidence frame absent from analysis log",r["errors"])
    def test_queue_accounting(self):
        p=self.root/"summary.json";r=json.loads(p.read_text())
        r["capture"]=dict(enqueued=1,unconsumed=0,read_count=1,queue_drops=0,stop_discards=0,
                          queue_metrics=dict(capacity=4,high_water=1,put_count=1,get_count=1,remaining=0,
                                             residence_bucket_counts=[1]+[0]*9))
        p.write_text(json.dumps(r))
        self.assertEqual(verify_session(self.root)["status"],"CONSISTENT")
        r["capture"]["queue_metrics"]["residence_bucket_counts"]=[0]*10
        p.write_text(json.dumps(r))
        self.assertIn("capture: queue metrics inconsistent",verify_session(self.root)["errors"])

    def test_numeric_overflow_is_not_finite_json(self):
        for value in ('1e999','-1e999'):
            with self.subTest(value=value),self.assertRaises(ValueError):
                strict_json('{"value":'+value+'}')
        self.assertEqual(strict_json('{"value":1e308}')["value"],1e308)
