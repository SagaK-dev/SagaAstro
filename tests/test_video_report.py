import unittest,tempfile,csv,json
from pathlib import Path
from importlib.util import find_spec
from sagaastro.video_report import event_index,export_index
from sagaastro.observe import observe

@unittest.skipUnless(find_spec("numpy") and find_spec("cv2"),"video dependencies absent")
class ReportTests(unittest.TestCase):
    def test_recorded_event_index_and_csv(self):
        import cv2,numpy as np
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);video=root/"video.avi"
            w=cv2.VideoWriter(str(video),cv2.VideoWriter_fourcc(*"MJPG"),10,(64,64))
            if not w.isOpened():w.release();self.skipTest("MJPG encoder unavailable")
            try:
                for i in range(18):
                    im=np.zeros((64,64,3),np.uint8)
                    if i==10:im[20:23,10:30]=230
                    w.write(im)
            finally:w.release()
            session=root/"session"
            observe(video,session,start_frame=2,end_frame=16,pre=2,post=2,archive_policy="deferred")
            r=event_index(session)
            self.assertEqual(len(r["events"]),1)
            e=r["events"][0]
            self.assertEqual(e["trigger_source_frame"],10)
            self.assertEqual(e["trigger_analysis_frame"],8)
            self.assertEqual(e["first_saved_source_frame"],8)
            self.assertEqual(e["last_saved_source_frame"],12)
            self.assertIsNone(r["capture_utc"])
            self.assertEqual(r["scientific_validity"],"NOT_ESTABLISHED")
            out=root/"events.csv"
            export_index(session,out)
            with out.open(encoding="utf-8-sig",newline="") as f:rows=list(csv.DictReader(f))
            self.assertEqual(rows[0]["trigger_source_frame"],"10")
            j=root/"events.json";export_index(session,j,format="json")
            self.assertEqual(json.loads(j.read_text()),r)
            with self.assertRaises(FileExistsError):export_index(session,out)
            with self.assertRaises(ValueError):export_index(session,session/"report.csv")
