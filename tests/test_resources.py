import tempfile,unittest
from threading import Event
from types import SimpleNamespace
from importlib.util import find_spec
from sagaastro.resource_monitor import ResourceMonitor

class ResourceTests(unittest.TestCase):
    def test_bounded_samples(self):
        with tempfile.TemporaryDirectory() as d:
            sampled=Event();calls=[]
            def reader():
                calls.append(1)
                if len(calls)>=2:sampled.set()
                return SimpleNamespace(rss=123)
            with ResourceMonitor(d,interval=.05,max_samples=2,reader=reader) as m:
                self.assertTrue(sampled.wait(5),"periodic resource sample not observed")
            r=m.report()
            self.assertEqual(len(r["samples"]),2)
            self.assertGreaterEqual(r["omitted_samples"],1)
            self.assertEqual(r["sampled_peak_rss_bytes"],123)
            self.assertGreaterEqual(r["final_sample"]["elapsed_s"],r["samples"][-1]["elapsed_s"])
            self.assertIsNone(r["gpu_usage"])
            self.assertEqual(r["leak_status"],"NOT_ESTABLISHED")
    def test_invalid(self):
        with self.assertRaises(ValueError):ResourceMonitor(".",interval=0)

@unittest.skipUnless(find_spec("cv2") and find_spec("numpy"),"video dependencies absent")
class PacedTests(unittest.TestCase):
    def test_accounting(self):
        from sagaastro.paced_replay import paced_replay
        r=paced_replay(width=64,height=64,fps=5,seconds=1)
        self.assertEqual(r["source_frames"],5)
        self.assertEqual(r["processed_frames"]+r["queue_dropped_frames"],5)
        self.assertEqual(r["integrity"],"CONSISTENT")
        self.assertEqual(r["real_camera_30fps"],"NOT_RUN")
