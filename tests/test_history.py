import tempfile,unittest,json,hashlib
from pathlib import Path
from importlib.util import find_spec
from sagaastro.history import scan_sessions,inspect_session,reanalyze

class HistoryTests(unittest.TestCase):
    def test_incomplete_and_bad(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for name,data in (("a",'{"format_version":1}'),("b","bad")):
                p=root/name;p.mkdir();(p/"session.json").write_text(data)
            rows={r["name"]:r for r in scan_sessions(root)["sessions"]}
            self.assertEqual(rows["a"]["completion"],"INCOMPLETE")
            self.assertEqual(rows["b"]["completion"],"UNREADABLE")
            self.assertEqual(inspect_session(root/"a")["integrity"]["status"],"INCONSISTENT")
            self.assertTrue(scan_sessions(root,limit=1)["truncated"])

@unittest.skipUnless(find_spec("cv2") and find_spec("numpy"),"video dependencies absent")
class ReplayTests(unittest.TestCase):
    def test_exact_source_reanalysis(self):
        import cv2,numpy as np
        from sagaastro.observe import observe
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);video=root/"source.avi"
            writer=cv2.VideoWriter(str(video),cv2.VideoWriter_fourcc(*"MJPG"),10,(64,64))
            if not writer.isOpened():
                writer.release();self.skipTest("MJPG encoder unavailable")
            try:
                for i in range(10):
                    image=np.zeros((64,64,3),dtype=np.uint8)
                    if i==6:image[20:23,15:30]=220
                    writer.write(image)
            finally:writer.release()
            original=root/"original";observe(video,original)
            before={str(p.relative_to(original)):hashlib.sha256(p.read_bytes()).hexdigest() for p in original.rglob("*") if p.is_file()}
            result=reanalyze(original,video,root/"derived",min_delta=25.)
            self.assertEqual(result["processed_frames"],10)
            self.assertEqual(inspect_session(root/"derived")["integrity"]["status"],"CONSISTENT")
            self.assertEqual(json.loads((root/"derived/reanalysis.json").read_text())["source_comparison"],"ENDPOINT_HASH_MATCH")
            self.assertEqual(before,{str(p.relative_to(original)):hashlib.sha256(p.read_bytes()).hexdigest() for p in original.rglob("*") if p.is_file()})
            with self.assertRaises(ValueError):reanalyze(original,video,original/"inside")
            other=root/"other.avi";other.write_bytes(b"wrong")
            with self.assertRaises(ValueError):reanalyze(original,other,root/"wrong")
