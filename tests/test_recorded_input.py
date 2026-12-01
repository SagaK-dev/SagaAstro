import unittest,tempfile,json
from pathlib import Path
from hashlib import sha256
from importlib.util import find_spec
from sagaastro.video_input import frame_range,inspect_video
from sagaastro.observe import observe
from sagaastro.verify import verify_session
from sagaastro.history import reanalyze

class RangeTests(unittest.TestCase):
    def test_ranges(self):
        self.assertEqual(frame_range(2,4),(2,4))
        for a,b in ((-1,None),(2,2),(2,1),(True,5),(0,3.5)):
            with self.assertRaises(ValueError):frame_range(a,b)

@unittest.skipUnless(find_spec("numpy") and find_spec("cv2"),"video dependencies absent")
class RecordedTests(unittest.TestCase):
    def setUp(self):
        import numpy as np,cv2
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.root=Path(temp.name);self.video=self.root/"recorded space.avi"
        w=cv2.VideoWriter(str(self.video),cv2.VideoWriter_fourcc(*"MJPG"),10,(64,64))
        if not w.isOpened():w.release();self.skipTest("MJPG encoder unavailable")
        try:
            for i in range(18):
                image=np.zeros((64,64,3),np.uint8)
                if i==10:image[20:22,10:30]=230
                w.write(image)
        finally:w.release()
    def test_range_and_reanalysis(self):
        before=sha256(self.video.read_bytes()).hexdigest()
        meta=inspect_video(self.video)
        self.assertEqual(meta["first_decoded_shape"],[64,64,3])
        root=self.root/"range"
        r=observe(self.video,root,start_frame=3,end_frame=15,archive_policy="deferred")
        self.assertEqual(r["processed_frames"],12)
        self.assertEqual(r["recorded_range"]["status"],"REQUESTED_COUNT_PROCESSED")
        self.assertEqual(r["capture"]["source_frames_skipped"],3)
        rows=[json.loads(x) for x in (root/"analysis.jsonl").read_text().splitlines()][:-1]
        self.assertEqual([x["source_frame_index"] for x in rows],list(range(3,15)))
        self.assertEqual(verify_session(root)["status"],"CONSISTENT")
        derived=reanalyze(root,self.video,self.root/"derived")
        self.assertEqual(derived["recorded_range"]["first_source_frame"],3)
        self.assertEqual(derived["recorded_range"]["last_source_frame"],14)
        self.assertEqual(sha256(self.video.read_bytes()).hexdigest(),before)
    def test_short_and_empty(self):
        r=observe(self.video,self.root/"short",start_frame=16,end_frame=30)
        self.assertEqual(r["processed_frames"],2)
        self.assertEqual(r["recorded_range"]["status"],"REQUESTED_COUNT_NOT_REACHED")
        r=observe(self.video,self.root/"empty",start_frame=30)
        self.assertEqual(r["processed_frames"],0)
        self.assertEqual(r["recorded_range"]["status"],"REQUESTED_COUNT_NOT_REACHED")
    def test_tampered_range(self):
        root=self.root/"tamper";observe(self.video,root,start_frame=2,end_frame=5)
        p=root/"analysis.jsonl";rows=[json.loads(x) for x in p.read_text().splitlines()]
        rows[0]["source_frame_index"]=99
        p.write_text("\n".join(map(json.dumps,rows))+"\n")
        self.assertEqual(verify_session(root)["status"],"INCONSISTENT")

    def test_progress_completion(self):
        from sagaastro.progress import read_progress
        root=self.root/"progress"
        observe(self.video,root,start_frame=2,end_frame=8,progress=True)
        row=read_progress(root)
        self.assertEqual(row["state"],"FINISHED")
        self.assertEqual(row["processed_frames"],6)
        self.assertEqual(row["expected_frames"],6)
        self.assertEqual(row["skipped_source_frames"],2)
    def test_cooperative_stop(self):
        from unittest.mock import patch
        root=self.root/"stop"
        with patch("sagaastro.progress.ProgressControl.stop_requested",return_value=True):
            r=observe(self.video,root,end_frame=18,progress=True)
        self.assertEqual(r["termination"],"USER_STOP")
        self.assertLess(r["processed_frames"],18)
        self.assertEqual(verify_session(root)["status"],"CONSISTENT")
