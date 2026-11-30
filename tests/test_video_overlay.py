import unittest,tempfile,json
from pathlib import Path
from importlib.util import find_spec
from sagaastro.video_overlay import export_overlay,digest

@unittest.skipUnless(find_spec("numpy") and find_spec("cv2"),"video dependencies absent")
class OverlayTests(unittest.TestCase):
    def test_range_mapping_and_source_binding(self):
        import numpy as np,cv2
        from sagaastro.observe import observe
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source=root/"video.avi"
            writer=cv2.VideoWriter(str(source),cv2.VideoWriter_fourcc(*"MJPG"),10,(64,64))
            if not writer.isOpened():writer.release();self.skipTest("MJPG unavailable")
            try:
                for i in range(18):
                    a=np.zeros((64,64,3),np.uint8)
                    if i==10:a[20:23,10:30]=230
                    writer.write(a)
            finally:writer.release()
            session=root/"session";observe(source,session,start_frame=2,end_frame=16,archive_policy="deferred")
            before=digest(source);log=digest(session/"analysis.jsonl")
            r=export_overlay(source,session,root/"out",start=8,end=13)
            self.assertEqual(r["output_frames"],5)
            self.assertEqual(r["decoded_output_frames"],5)
            self.assertEqual(r["output_fps"],10)
            rows=[json.loads(x) for x in (root/"out/frames.jsonl").read_text().splitlines()]
            self.assertEqual([x["source_frame_index"] for x in rows],list(range(8,13)))
            self.assertEqual([x["analysis_index"] for x in rows],list(range(6,11)))
            self.assertEqual(r["outputs"]["annotated.avi"]["sha256"],digest(root/"out/annotated.avi"))
            self.assertEqual(before,digest(source));self.assertEqual(log,digest(session/"analysis.jsonl"))
            with self.assertRaises(ValueError):export_overlay(source,session,root/"bad",start=0,end=4)
            with source.open("ab") as f:f.write(b"x")
            with self.assertRaises(ValueError):export_overlay(source,session,root/"changed")
            self.assertFalse((root/"changed").exists())
