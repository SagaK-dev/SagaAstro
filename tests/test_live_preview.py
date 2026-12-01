import unittest,tempfile
from pathlib import Path
from importlib.util import find_spec

@unittest.skipUnless(find_spec("cv2") and find_spec("numpy"),"video dependencies absent")
class PreviewTests(unittest.TestCase):
    def test_latest_only_and_night(self):
        import numpy as np,cv2
        from sagaastro.live_preview import PreviewPublisher,read_preview
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);image=np.full((1080,1920,3),100,np.uint8);image.setflags(write=False)
            def row(i):return dict(index=i,source_frame_index=i,generation=0,arrival_utc="fixture",
                media_position_ms=None,timing_status="UNKNOWN",presentation_timestamp=None,arrival_monotonic_ns=0,
                detection=dict(blobs=[]),tracking=dict(assignments=[]))
            p=PreviewPublisher(root,night=True)
            for i in range(40):p.offer(image,row(i),dict(processed_frames=i+1))
            stats=p.finish();self.assertTrue(stats["worker_stopped"])
            self.assertEqual(stats["errors"],0);self.assertEqual(stats["offered"],stats["published"]+stats["replaced"])
            self.assertGreater(stats["replaced"],0)
            r,jpeg=read_preview(root);self.assertEqual(r["index"],39)
            self.assertEqual((r["width"],r["height"]),(960,540))
            out=cv2.imdecode(np.frombuffer(jpeg,np.uint8),1)
            self.assertGreater(float(out[200,200,2]),float(out[200,200,1])+30)
            self.assertTrue(np.all(image==100))
            self.assertEqual([x.name for x in root.iterdir()],["latest-preview.json"])
    def test_recorded_preview_noninterference(self):
        import numpy as np,cv2,json
        from sagaastro.observe import observe
        from sagaastro.verify import verify_session
        from sagaastro.live_preview import read_preview
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source=root/"video.avi";w=cv2.VideoWriter(str(source),cv2.VideoWriter_fourcc(*"MJPG"),10,(64,64))
            if not w.isOpened():w.release();self.skipTest("MJPG unavailable")
            try:
                for i in range(16):
                    a=np.zeros((64,64,3),np.uint8)
                    if i==9:a[20:23,10:35]=230
                    w.write(a)
            finally:w.release()
            a=observe(source,root/"base",archive_policy="deferred")
            b=observe(source,root/"preview",archive_policy="deferred",progress=True,dashboard=True)
            self.assertEqual(a["processed_frames"],b["processed_frames"])
            self.assertEqual(a["pixel_components"],b["pixel_components"])
            self.assertEqual(a["archive"]["png_bytes"],b["archive"]["png_bytes"])
            def records(path):
                return [(r["index"],r["detection"],r["tracking"]) for line in (path/"analysis.jsonl").read_text().splitlines() if (r:=json.loads(line))["type"]=="frame"]
            self.assertEqual(records(root/"base"),records(root/"preview"))
            self.assertEqual(verify_session(root/"preview")["status"],"CONSISTENT")
            self.assertFalse((root/"base/latest-preview.json").exists())
            r,_=read_preview(root/"preview");self.assertEqual(r["index"],15)
            self.assertEqual(b["dashboard_preview"]["errors"],0)

    def test_cooperative_stop_and_preview_finalization(self):
        import numpy as np,time,threading
        from datetime import datetime,timezone
        from sagaastro.capture import Frame
        from sagaastro.observe import observe
        from sagaastro.progress import request_stop
        from sagaastro.verify import verify_session
        from sagaastro.live_preview import read_preview
        class Source:
            def __init__(self):self.i=0
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def read(self):
                time.sleep(.02);i=self.i;self.i+=1
                if i>=250:return None
                return Frame(i,np.zeros((64,64,3),np.uint8),datetime.now(timezone.utc).isoformat(),time.monotonic_ns(),None)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"session";result=[];errors=[]
            def work():
                try:result.append(observe(0,root,capture_factory=Source,progress=True,dashboard=True,archive_policy="deferred"))
                except Exception as e:errors.append(e)
            thread=threading.Thread(target=work);thread.start()
            deadline=time.monotonic()+5
            while not (root/"latest-preview.json").exists() and thread.is_alive() and time.monotonic()<deadline:time.sleep(.02)
            if root.is_dir():request_stop(root)
            thread.join(10)
            self.assertFalse(thread.is_alive());self.assertFalse(errors,errors)
            self.assertEqual(result[0]["termination"],"USER_STOP")
            self.assertLess(result[0]["processed_frames"],250)
            self.assertTrue(result[0]["dashboard_preview"]["worker_stopped"])
            self.assertEqual(verify_session(root)["status"],"CONSISTENT")
            r,_=read_preview(root);self.assertEqual(r["telemetry"]["processed_frames"],result[0]["processed_frames"])
